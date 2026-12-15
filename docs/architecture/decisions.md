# ContentOS — Architecture Decision Records (ADRs)

**Status:** Approved & Implemented through Phase 2 (Phases 0–2 Complete; Phase 3+ Pending Approval)  
**Organization:** Nightclub  
**Scope:** Core Platform, Content Intelligence OS, Revenue OS, Shared Intelligence, Infrastructure

---

## ADR-001: Modular Monolith Over Microservices for Initial Build & VPS Footprint

- **Context:** ContentOS spans two rich product domains (Content Intelligence OS and Revenue OS) plus shared AI/background processing, deployed initially on a single Hostinger KVM 4 VPS.
- **Decision:** Build the backend as a **modular monolith** in Python 3.12 + FastAPI (`apps/api`), organized into strict domain packages (`core`, `intelligence`, `revenue`, `shared_ai`) communicating via typed internal Python service interfaces and PostgreSQL transactions rather than HTTP/gRPC between services. Background workers (`services/workers`) and scheduler (`services/scheduler`) import the same domain modules and share the repository codebase.
- **Consequences:**
  - *Pros:* Zero inter-service network overhead, ACID transactions across domain boundaries (e.g., linking audit logs to deals or persona updates), single deployment artifact, low RAM overhead on a single VPS, simpler debugging with shared correlation IDs.
  - *Cons:* Requires disciplined module boundary enforcement (enforced via import linting / `import-linter` in CI) so modules don't become a tangled monolith.
  - *Exit Strategy:* Because modules communicate through service interfaces and domain events (via Redis/Celery), any high-load subsystem (e.g., ingestion connectors or AI pipeline) can later be extracted into an independent service without rewriting business logic.

---

## ADR-002: PostgreSQL + pgvector as Single Source of Truth (Relational + Vector)

- **Context:** ContentOS requires ACID financial ledgers (invoices, GST, payments), multi-tenant relational isolation, and semantic similarity search (persona-to-content matching, topic clustering, deduplication).
- **Decision:** Use **PostgreSQL 16** with the **`pgvector`** extension (`HNSW` or `IVFFlat` indexes) as the sole persistent relational + vector store. Use strict relational tables and `NUMERIC(14, 2)` / `NUMERIC(5, 2)` fixed-point types for all financial records; reserve `JSONB` strictly for semi-structured connector payloads, onboarding answers, and versioned snapshots.
- **Consequences:**
  - *Pros:* Eliminates running a separate vector database container (saving 1–2 GB RAM on the VPS), allows atomic joins between tenant ownership (`organization_id`, `workspace_id`), freshness timestamps, and vector similarity queries (`<=>` cosine distance).
  - *Cons:* Very high-scale vector workloads (>10M active embeddings) would eventually benefit from dedicated vector indexing or partitioning; mitigated by pruning/archiving embeddings older than retention horizons.

---

## ADR-003: Multi-Tenant Isolation Strategy (Shared Schema + Mandatory Backend Enforcement + Mandatory RLS)

- **Context:** ContentOS serves Nightclub internal creators initially and commercial independent creators/agencies later. Cross-tenant leakage of financial data (brand deals, GST invoices) or unreleased scripts is a critical security risk.
- **Decision:** Use a **shared-database, shared-schema** multi-tenant model where every tenant-owned table carries `organization_id` (and `workspace_id` where workspace-scoped). Enforce tenant isolation via three **mandatory** layers:
  1. **Mandatory FastAPI & Worker Context Validation (`TenantContext`):** API requests derive `organization_id` and `workspace_id` strictly from verified JWT/session + `organization_memberships` / `workspace_memberships` lookup (never trusting client-supplied org IDs). Tenant-scoped Celery workers validate active `(organization_id, workspace_id)` before executing any tenant work.
  2. **Scoped Repository Base Class:** All tenant-owned queries require `TenantContext` in their repository interface.
  3. **Mandatory PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`):** Every tenant-owned table enables both `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`. The application database role (`contentos_app`) runs with `NOBYPASSRLS` and is distinct from the schema migration role (`contentos_migrator`). Transactions bind tenant scope via `SELECT set_config('app.current_org_id', :org_id, true)` (`is_local=true`, transaction-scoped for connection pooling safety), and policies fail closed when unset.
- **Consequences:**
  - *Pros:* Simple migrations, efficient connection pooling, and non-bypassable database-enforced isolation even if an application query omits a `WHERE` clause.
  - *Cons:* Requires strict transaction-scoped session wrapping in both FastAPI and Celery workers plus dedicated connection-pooling isolation tests in CI; platform-wide discovery tables (`discovered_content`) must live in a shared catalog namespace cleanly separated from tenant-private tables (`recommendations`, `content_drafts`, `sponsorship_deals`, `invoices`).

---

## ADR-004: Provider-Agnostic AI Gateway & Jev/Jeff Decision Engine Adapter

- **Context:** The brief references a decision model named **Jev / Jeff**, whose exact identity, provider, endpoint, and pricing are unconfirmed. Furthermore, running 1,000+ raw discovered items through heavy LLMs every 1–2 hours would saturate inference hardware or incur unwanted costs.
- **Decision:**
  1. Route all AI calls through an internal **AI Model Gateway** (backed by LiteLLM / provider-agnostic Ollama HTTP adapter) supporting configurable model selection, timeout handling, retries, Pydantic structured-output validation, model capability checks, observability (`model_name`, `model_version`, `prompt_version`, `inference_duration_ms`, token/usage estimates), and separate configurations for six task profiles: `general_reasoning`, `fast_classification`, `content_analysis`, `content_generation`, `embeddings`, and `validation_evaluation`.
  2. Implement the **Jev/Jeff Decision Engine** behind a `DecisionModelAdapter` interface with a baseline deterministic + local-Ollama hybrid fallback until Jev/Jeff's identity is confirmed.
  3. Enforce a **mandatory multi-stage funnel**: deterministic rules + local embedding cosine similarity + Decision Engine (`Jev/Jeff` adapter) narrow **1,000** candidates down to **100** shortlisted candidates, and the independent Validator Sub-Agent evaluates **all 100** shortlisted candidates using economical structured micro-batching before selecting up to the best 10 (`score > 5.0`).
- **Consequences:**
  - *Pros:* Zero lock-in to an unconfirmed model; predictable local compute usage; full auditability (`scoring_version`, `model_name`, `model_version`, `prompt_version`, `inference_duration_ms`).
  - *Cons:* Requires upfront model benchmarking and explicit schema validation/repair for smaller open-source models.

---

## ADR-005: Local Ollama-First AI Inference & Strict Cloud Opt-In Policy *(Global Requirement)*

- **Context:** ContentOS handles private creator personas, unreleased scripts, client details, and financial records, and must run normal development and default operations without paid cloud AI API keys or subscriptions. At the same time, local developer hardware differs from a Hostinger KVM 4 VPS.
- **Decision:**
  1. **Local Ollama Default:** Use a locally hosted **Ollama** runtime and free/open-source Ollama-compatible models as the default inference and local embedding provider across all AI capabilities.
  2. **Cloud Providers Disabled by Default:** OpenAI, Anthropic, Gemini, and all other paid cloud AI providers remain **disabled by default** (`CLOUD_AI_ENABLED=false`) and require explicit project-owner authorization before enabling or incurring any API commitment.
  3. **No Silent Fallback & Graceful Degradation:** Never silently fall back to paid cloud inference when Ollama is unavailable. Clearly report unavailable AI functionality and continue serving non-AI features (CRM, Revenue OS, deterministic trend metrics, manual drafting).
  4. **Data Privacy Boundary:** Never send private creator personas, unpublished content, client information, or financial records to external AI providers without explicit authorization.
  5. **Dev vs VPS Separation & Benchmarking Gate:** Maintain separate Ollama endpoint configurations for local development vs VPS production (never assuming developer-local Ollama is reachable from production). Before deploying or downloading any model on the VPS or dev environment, benchmark memory requirements, latency, output quality, disk footprint, and hardware compatibility, and obtain owner approval before downloading large models or modifying existing Ollama setups.
- **Consequences:**
  - *Pros:* Zero mandatory cloud AI spend, strong IP/financial privacy, reproducible local development without commercial API keys.
  - *Cons:* Inference latency and concurrent throughput on CPU-only VPS hardware depend on carefully benchmarked quantized open-source models and strict queue concurrency limits.

---

## ADR-006: Celery + Redis with Dedicated Queues and Persistent Beat Scheduler

- **Context:** ContentOS requires periodic discovery (30–60 min), trend/recommendation refreshes (1–2 hrs), analytics syncs, and daily financial payment reminders with retries, idempotency, and dead-letter handling.
- **Decision:** Use **Redis** as broker/lock backend and **Celery** workers split across dedicated queues (`ingestion`, `analysis`, `ai_eval`, `analytics`, `notifications`, `finance_reminders`) plus a persistent Beat scheduler (or `celery-redbeat` / DB-backed beat) with Redis distributed locks (`SET NX EX`) to prevent overlapping scheduled runs.
- **Consequences:**
  - *Pros:* Isolates slow/rate-limited AI calls from time-sensitive notifications and financial reminders; crash-safe task acknowledgment (`acks_late=True`, `reject_on_worker_lost=True`).
  - *Cons:* Requires careful worker concurrency tuning on the VPS to stay within container memory limits.

---

## ADR-007: Monorepo Layout & Shared Contract Discipline

- **Context:** Frontend (`Next.js` TypeScript) and Backend (`FastAPI` Python) must stay strictly aligned across 20+ API route groups.
- **Decision:** Maintain a unified monorepo (`apps/web`, `apps/api`, `services/workers`, `services/scheduler`, `infrastructure`, `docs`, `tests`). Generate OpenAPI 3.1 schemas directly from FastAPI Pydantic models and derive TypeScript client types into `packages/api-contracts` (via `openapi-typescript`), eliminating hand-maintained duplicate DTOs.
- **Consequences:**
  - *Pros:* Compile-time API contract safety in the frontend; single source of truth in backend Pydantic schemas.
  - *Cons:* Requires a simple codegen check in CI to ensure `packages/api-contracts` matches `apps/api` OpenAPI output.

---

## ADR-008: Financial Ledger Integrity, Decimal Arithmetic & Human-Gated External Emails

- **Context:** Revenue OS handles Indian GST (CGST, SGST, IGST), inclusive/exclusive tax pricing, TDS deductions, partial payments, payment reversals, credit notes, invoice cancellations, and automated payment reminders to external brand/agency contacts.
- **Decision:**
  1. Store and compute all currency values using PostgreSQL `NUMERIC(14, 2)` and Python `decimal.Decimal` (`ROUND_HALF_UP`), never IEEE-754 floats.
  2. Make the **payment & credit-note ledger the single source of truth** for outstanding invoice balances, separating `cash_received` from `tds_deducted`, supporting partial payments and explicit `REVERSAL`/`REFUND` entries, and locking issued invoices as immutable (post-issue adjustments require formal `credit_notes` or audited `CANCELLED` status; `DELETE` is revoked for the app DB role).
  3. Keep GST rules configurable per organization/transaction and explicitly subject to Chartered Accountant (CA) review prior to commercial/production billing.
  4. Default payment reminders in MVP to **internal creator/finance notifications + generated reminder drafts**; gate automatic external SMTP/API sending behind explicit workspace opt-in, verified sender domain/address, per-invoice idempotency keys, and rate limits.
  5. Record immutable `financial_audit_events` for every tax override, invoice issuance, credit note, payment/reversal entry, or deal stage transition.
- **Consequences:**
  - *Pros:* Prevents rounding discrepancies in GST invoices and protects creator-brand relationships from accidental duplicate or premature automated dunning emails.
  - *Cons:* Requires explicit sender verification UX before enabling auto-send.

---

## ADR-009: Compliant, Capability-Declared Discovery Connectors

- **Context:** ContentOS targets 10 discovery sources (YouTube, Reddit, X, Instagram, TikTok, Google Trends, Product Hunt, Hacker News, RSS, tech news), which vary dramatically in official API availability, cost, and TOS restrictions.
- **Decision:** Every connector must implement a typed `ContentSourceAdapter` with an explicit `ConnectorCapabilities` declaration (auth method, allowed fields, quota limits, freshness latency, TOS restrictions, estimated cost). **No unauthorized scraping, password collection, or anti-bot/CAPTCHA bypass is permitted.** Unsupported or paywalled sources (e.g., TikTok public analytics, X free-tier search, Instagram public competitor scraping) must either use official APIs/approved third-party providers or fall back to **Manual Evidence Import** (URL + user-supplied context / CSV).
- **Consequences:**
  - *Pros:* Legal and platform-TOS compliance; zero risk of IP bans on the VPS; honest evidence confidence tagging.
  - *Cons:* Initial automated discovery relies primarily on high-feasibility sources (YouTube Data API v3, Reddit API, Hacker News API, RSS/Atom feeds, Product Hunt GraphQL API, and authenticated creator Instagram Graph API).

---

## ADR-010: Local Ollama-First AI Gateway, Deterministic Persona Compilation & Embedding Dimension Verification

- **Context:** ContentOS Consolidated Phase 1 requires persona compilation, optional LLM refinement, and vector embeddings. On the target host machine, Ollama (`v0.34.2`) has `qwen3-coder:latest` (~18.56 GB) installed and no dedicated embedding model downloaded yet (`nomic-embed-text` outputs 768 dims by default whereas the approved `persona_versions.embedding` schema column is `VECTOR(1536)`).
- **Decision:**
  1. Keep `CLOUD_AI_ENABLED=false` by default and enforce `assert_local_only()` inside `contentos.shared_ai.gateway.AIModelGateway`. Zero automatic paid cloud inference or cloud embedding fallback is permitted.
  2. Compile `PersonaVersion` deterministically first (`_compile_sections_from_onboarding`) so onboarding completion is fast, offline-resilient, and never fabricates creator metrics.
  3. Keep `persona_versions.embedding` as `VECTOR(1536)` (`OLLAMA_EMBEDDING_DIMENSIONS=1536`) in `0004_phase1_onboarding_persona.py` without downloading unapproved models.
  4. Verify embedding length (`len(vector) == OLLAMA_EMBEDDING_DIMENSIONS`) in `AIModelGateway.embed_text()` prior to persistence. When Ollama is unreachable, lacks the embedding model, or returns a mismatched dimension (e.g., 768 vs 1536), record `embedding=None` and `embedding_status='unavailable' | 'dimension_mismatch'` explicitly rather than silently truncating or corrupting vector search.
- **Consequences:**
  - *Pros:* Zero unexpected cloud AI spend; onboarding always succeeds offline; prevents vector-index dimensionality poisoning; explicit operator telemetry when enabling an embedding model.
  - *Cons:* Semantic similarity matching awaits project-owner approval of a matching 1536-dim local embedding model (or an explicit schema migration ADR to match an approved local model such as `nomic-embed-text` at 768 dims).
