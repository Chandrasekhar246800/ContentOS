# ContentOS — Hostinger KVM 4 VPS Capacity & Resource Budget

**Critical Verification Rule:** Do **NOT** assume exact Hostinger KVM 4 hardware specs without running live verification on the provisioned server before Phase 13 / production deployment. Hostinger plan specifications can vary by region, purchase date, and OS overhead.

---

## 1. Pre-Deployment Verification Checklist (Mandatory)

Run the following read-only verification commands on the target VPS once provisioned and record observed values in this table:

| Check | Command | Recorded Value (Fill on Provisioning) | Minimum Viable Threshold |
|---|---|---|---|
| **vCPU Count & Model** | `lscpu \| grep -E 'Model name\|CPU\(s\)'` | *TBD — Verify on host* | >= 4 vCPUs |
| **Total & Available RAM** | `free -h` | *TBD — Verify on host* | >= 12–16 GB RAM |
| **Swap Configuration** | `swapon --show` | *TBD — Verify on host* | 2–4 GB swap recommended as OOM cushion |
| **Disk Capacity & Type** | `df -h /` and `lsblk -d -o name,rota,size` | *TBD — Verify on host* | >= 100 GB NVMe/SSD (at least 40% free headroom) |
| **OS & Kernel** | `cat /etc/os-release && uname -r` | *TBD — Verify on host* | Ubuntu 24.04 LTS / Debian 12 (Docker-supported) |
| **Network Bandwidth / Port Rules** | `ip a` + Hostinger hPanel firewall check | *TBD — Verify on host* | Ports 80/443 open; SSH hardened; no outbound SMTP block if email enabled |
| **Provider Backups** | Hostinger hPanel snapshot/backup status | *TBD — Verify on host* | Automated VPS snapshots + off-host DB backup bucket |

---

## 2. Provisional Container Resource Budget (Planning Envelope)

Assuming a standard 4 vCPU / 16 GB RAM planning envelope (to be adjusted immediately after running Section 1 verification; includes a fallback 8 GB profile below):

| Container / Service | CPU Limit | Memory Reservation | Memory Hard Limit (`mem_limit`) | Storage Allocation | Notes |
|---|---|---|---|---|---|
| `reverse-proxy` (Caddy / Nginx) | 0.25 vCPU | 64 MB | 256 MB | 1 GB (logs rotated) | TLS termination, gzip/brotli, rate limiting |
| `web` (Next.js standalone) | 0.75 vCPU | 256 MB | 1.0 GB | 2 GB | SSR + static assets; `NODE_OPTIONS=--max-old-space-size=768` |
| `api` (FastAPI + Uvicorn/Gunicorn) | 1.00 vCPU | 384 MB | 1.5 GB | 2 GB | 2–4 worker processes depending on vCPU count |
| `postgres` (PostgreSQL 16 + pgvector) | 1.00 vCPU | 1.5 GB | 4.0 GB | 40–60 GB | `shared_buffers=1GB`–`2GB`, `work_mem=16MB`, `effective_cache_size=3GB` |
| `redis` (Redis 7) | 0.25 vCPU | 128 MB | 512 MB | 2 GB | AOF persistence enabled; `maxmemory 384mb`, `noeviction` for Celery broker reliability |
| `worker-core` (Celery: `ingestion,analysis,notifications,finance_reminders`) | 0.50 vCPU | 256 MB | 1.5 GB | 2 GB | Concurrency 2–4; `--max-tasks-per-child=200` to prevent Python leak bloat |
| `worker-ai` (Celery: `ai_eval,analytics`) | 0.50 vCPU | 256 MB | 1.5 GB | 1 GB | Concurrency 1–2 (serializes local Ollama inference to prevent CPU/RAM contention) |
| `scheduler` (Celery Beat) | 0.15 vCPU | 64 MB | 256 MB | 256 MB | Single instance only; persistent schedule |
| `monitoring` (Prometheus + cAdvisor/Grafana-lite or Uptime/Loki-lite) | 0.35 vCPU | 256 MB | 1.0 GB | 10 GB | Keep minimal; 14-day retention |
| **OS + Docker Daemon + Headroom** | — | — | ~4.5 GB headroom | ~30 GB | Page cache, Docker image layers, tmp, backups staging |
| **Total Container Hard Limits** | **4.75 vCPU (burstable)** | **3.15 GB** | **11.5 GB** | **~60 GB** | Safe within 16 GB RAM host |

### Compact 8 GB RAM Fallback Profile (If Verified RAM < 12 GB)
If the provisioned VPS only provides 8 GB RAM:
- Merge `worker-core` and `worker-ai` into a single `worker` container (`1.5 GB` limit, concurrency `2`) using Celery `-Q` multi-queue consumption.
- Cap `postgres` `mem_limit` at `2.0 GB` (`shared_buffers=512MB`).
- Replace self-hosted Grafana/Prometheus stack with lightweight structured JSON logs + external uptime ping + `docker stats` health script (`< 256 MB`).

---

## 2A. Local Ollama Runtime & Model Benchmarking Gate (Production vs Local Dev)
Per **ADR-005 (Local Ollama-First AI)**:
- **Environment Separation:** Local development connects to developer-hosted Ollama via explicit dev configuration; production **must never** assume a developer's local Ollama instance is reachable.
- **VPS Benchmarking Required Before Model Selection:** Before deploying or downloading any Ollama model on Hostinger KVM 4:
  1. Verify exact live VPS RAM, vCPU instruction sets (AVX2/AVX-512), and free NVMe disk space.
  2. Benchmark candidate open-source quantized models (for embeddings, fast classification, reasoning, generation, and validation) for **peak RSS memory**, **tokens/sec latency**, **structured JSON adherence**, and **multilingual output quality**.
  3. Reserve dedicated memory/CPU headroom for the Ollama runtime (or an owner-approved private inference host) without starving PostgreSQL or Redis.
  4. **Approval Gate:** Do **not** download large models or modify existing Ollama setups without explicit project-owner approval. If Ollama is unavailable on the VPS, AI features degrade gracefully (never falling back to paid cloud APIs).

---

## 3. Storage & Asset Guardrails
- **Object Storage Offload:** Contract PDFs, invoice PDFs, creator media thumbnails, and database backups **must** live in S3-compatible object storage (e.g., Cloudflare R2, Backblaze B2, or AWS S3) — never on local container filesystems or inside PostgreSQL `BYTEA`.
- **No Full Video Downloads:** Discovery connectors fetch metadata, transcripts/captions (where officially available), and thumbnail URLs only. Full video binaries are never downloaded to the VPS.
- **Data Retention:**
  - Raw `discovered_content` older than 90 days without user save/publication link is pruned or archived to cold parquet/JSONL in object storage.
  - `content_metrics_snapshots` older than 30 days are downsampled to daily snapshots.
  - Docker log driver configured with `max-size: "20m"`, `max-file: "5"` on every container.
