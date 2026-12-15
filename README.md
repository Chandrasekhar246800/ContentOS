# ContentOS

**Organization:** Nightclub  
**Project Status:** Consolidated Phase 1 — Creator Onboarding & Persona Engine *(Complete — Pending Owner Approval for Consolidated Phase 2)*  

ContentOS is a multi-tenant AI-powered **Creator Intelligence & Revenue Operating System** built as a modular monolith (`Next.js` + `FastAPI` + `PostgreSQL 16 + pgvector` + `Redis 7 / Celery`), targeted for eventual deployment on a Hostinger KVM 4 VPS.

---

## Local Development Quick Start (Phase 1 Foundation)

### Prerequisites
- Docker Desktop / Docker Engine with Docker Compose v2+
- Node.js 22+ (`npm`) for local frontend tooling / OpenAPI TypeScript contract generation
- Python 3.12 (containerized) or Python 3.11+ locally for backend tests

### 1. Configure Environment
```bash
cp .env.example .env
```
*(By default, PostgreSQL binds host loopback `127.0.0.1:5433` and internal network `postgres:5432` to avoid colliding with any existing local Postgres on `5432`.)*

### 2. Start All Development Services
```bash
docker compose up --build -d
```

### 3. Run Database Migrations
```bash
docker compose exec api alembic -c /app/apps/api/alembic.ini upgrade head
```

### 4. Inspect Logs & Stop Services
```bash
docker compose logs -f
docker compose down
```

### 5. Regenerate OpenAPI & TypeScript API Contracts
```bash
python infrastructure/scripts/export_openapi.py
npm run contracts:generate
```

---

## Phase 1 (Consolidated) & Phase 0 Engineering Docs

### Consolidated Phase 1 — Creator Onboarding & Persona Engine
- [`docs/phases/consolidated-phase-1-audit-and-design.md`](./docs/phases/consolidated-phase-1-audit-and-design.md) — Stage A audit report, Ollama/embedding dimension alignment, and Stage B technical/UI design.
- [`docs/phases/consolidated-phase-1-completion-report.md`](./docs/phases/consolidated-phase-1-completion-report.md) — Verified Phase 1 Creator Onboarding & Persona Engine implementation and test report.

### Consolidated Phase 0 — Foundation, Auth & Multi-Tenancy *(Prior Phases 0–2)*
- [`docs/phases/phase-2-technical-design.md`](./docs/phases/phase-2-technical-design.md) — Auth, session rotation, org/workspace hierarchy, split memberships, RBAC, and `FORCE RLS` architecture.
- [`docs/security/phase-2-rbac-matrix.md`](./docs/security/phase-2-rbac-matrix.md) — Role RBAC permission matrix and `member` baseline reconciliation.
- [`docs/security/phase-2-rls-verification.md`](./docs/security/phase-2-rls-verification.md) — PostgreSQL 16 `FORCE RLS`, role privilege, and pooling verification report.
- [`docs/phases/phase-2-completion-report.md`](./docs/phases/phase-2-completion-report.md) — Auth & multi-tenancy completion and 10-point security closeout report.
- [`docs/phases/phase-1-technical-design.md`](./docs/phases/phase-1-technical-design.md) — Monorepo, database, API, frontend, worker/scheduler, and Docker foundation design.
- [`docs/phases/phase-1-completion-report.md`](./docs/phases/phase-1-completion-report.md) — Monorepo foundation verification and acceptance report.

### Phase 0 Master Specifications
- [`ContentOS_Architecture.html`](./ContentOS_Architecture.html) — Standalone interactive architecture overview.
- [`implementation.md`](./implementation.md) — Master engineering blueprint (schema, `/api/v1` contracts, agents, ledger, security, testing).
- [`design.md`](./design.md) — Raw, style-agnostic UI structural specification.
- [`docs/architecture/decisions.md`](./docs/architecture/decisions.md) — Architecture Decision Records (ADR-001 through ADR-009).
- [`docs/integrations/feasibility.md`](./docs/integrations/feasibility.md) — Official API feasibility, rate limits, and compliant fallback matrix.
- [`docs/security/threat-model.md`](./docs/security/threat-model.md) — Multi-tenant threat model, `FORCE RLS`, OAuth state/PKCE, and financial ledger controls.
- [`docs/deployment/vps-capacity.md`](./docs/deployment/vps-capacity.md) — Hostinger KVM 4 pre-deployment hardware verification checklist and container budgets.
- [`docs/phases/roadmap.md`](./docs/phases/roadmap.md) — Incremental delivery plan (Phases 0–13).
