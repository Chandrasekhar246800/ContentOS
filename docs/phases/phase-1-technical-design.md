# ContentOS — Phase 1 Technical Design (`phase-1-technical-design.md`)

**Phase:** 1 — Project Foundation  
**Organization:** Nightclub  
**Authorization Scope:** Engineering foundation only (no auth, multi-tenancy business logic, onboarding, AI agents, connectors, or Revenue OS features).

---

## 0. Phase 0 Pre-Implementation Verification Record

Prior to creating any application code, all 9 Phase 0 documents (`README.md`, `implementation.md`, `design.md`, `ContentOS_Architecture.html`, `docs/architecture/decisions.md`, `docs/integrations/feasibility.md`, `docs/security/threat-model.md`, `docs/phases/roadmap.md`, `docs/deployment/vps-capacity.md`) were inspected directly on disk and verified:

| Verification Check | Status | Verified Location |
|---|---|---|
| 1,000 → 100 (Decision) → All 100 Validated → Top ≤10 funnel | Confirmed | `implementation.md`, `decisions.md`, `ContentOS_Architecture.html`, `roadmap.md` |
| Mandatory PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY` | Confirmed | `implementation.md`, `decisions.md` (ADR-003), `threat-model.md` |
| `NOBYPASSRLS` application DB role (`contentos_app`) vs `contentos_migrator` | Confirmed | `implementation.md`, `decisions.md`, `threat-model.md` |
| Transaction-scoped tenant context (`set_config(..., true)`) & pooling safety | Confirmed | `implementation.md`, `decisions.md`, `threat-model.md` |
| Separate `organization_memberships` and `workspace_memberships` | Confirmed | `implementation.md`, `design.md`, `roadmap.md` |
| Creator-specific learning affinities & creative metadata | Confirmed | `implementation.md`, `design.md`, `ContentOS_Architecture.html`, `roadmap.md` |
| Financial ledger source-of-truth, cash vs TDS separation, credit notes, immutable invoices | Confirmed | `implementation.md`, `decisions.md` (ADR-008), `design.md`, `threat-model.md` |
| Compliant integration gates (YouTube 10k quota, Reddit commercial license gate, X/TikTok deferred, Manual imports preserved) | Confirmed | `feasibility.md`, `implementation.md`, `roadmap.md`, `ContentOS_Architecture.html` |

---

## 1. System Architecture & Monorepo Boundaries

ContentOS preserves a **modular monolith** architecture. All backend domain modules live inside `apps/api/src/contentos/` and are imported directly by the API server and Celery workers/scheduler—eliminating internal microservice HTTP hops.

| Path | Responsibility | Code Sharing / Communication |
|---|---|---|
| `apps/web` | Next.js App Router frontend (TypeScript strict, Tailwind CSS, shadcn/ui conventions). | Communicates with `apps/api` over HTTP (`/healthz`, `/readyz`, `/api/v1/*`) using types generated in `packages/api-contracts`. |
| `apps/api` | FastAPI modular monolith (`core`, `intelligence`, `revenue`, `shared_ai`, `connectors`, `infra`) + Alembic migrations. | Exposes REST + OpenAPI 3.1; shares domain/infra Python package (`contentos`) with `services/workers` and `services/scheduler`. |
| `services/workers` | Celery worker entrypoint consuming the 6 named queues (`ingestion`, `analysis`, `ai_eval`, `analytics`, `notifications`, `finance_reminders`). | Imports `contentos` package (`contentos.infra`, `contentos.tasks`); communicates via Redis broker and PostgreSQL. |
| `services/scheduler` | Celery Beat persistent scheduler entrypoint. | Imports Celery app & beat schedule definitions; dispatches periodic tasks into Redis queues (no real business jobs in Phase 1). |
| `packages/api-contracts` | Machine-generated `openapi.json` and TypeScript schema types (`src/generated/api-types.ts`). | Generated from `apps/api` OpenAPI export via `openapi-typescript`; consumed by `apps/web` to prevent manual DTO duplication. |
| `infrastructure` | Dockerfiles (`infrastructure/docker`), PostgreSQL role/extension init SQL (`infrastructure/docker/postgres`), dev scripts (`infrastructure/scripts`), proxy/monitoring placeholders. | Used by `docker-compose.yml` and CI. |
| `tests` | Cross-cutting `unit`, `integration`, `smoke`, and `security` test suites (alongside `apps/api/tests`). | Executed locally and in GitHub Actions CI. |
| `docs` | Architecture, integration feasibility, security threat model, VPS capacity, and phase design/completion docs. | Source of truth for engineering standards. |

---

## 2. Development Environment Architecture (Docker Compose)

Local development runs via `docker-compose.yml` on an isolated bridge network (`contentos_dev_net`):

| Service Name | Image / Build | Internal Port | Host Exposed Port (Dev Only) | Health Check | Volumes | Dependencies |
|---|---|---|---|---|---|---|
| `postgres` | `pgvector/pgvector:pg16` | `5432` | `127.0.0.1:${POSTGRES_HOST_PORT:-5433}:5432` (avoids colliding with local Postgres on 5432) | `pg_isready -U contentos_migrator -d contentos` | `postgres_data:/var/lib/postgresql/data` + init script | None |
| `redis` | `redis:7-alpine` | `6379` | `127.0.0.1:${REDIS_HOST_PORT:-6379}:6379` | `redis-cli ping` | `redis_data:/data` | None |
| `api` | `infrastructure/docker/api.Dockerfile` (Python 3.12-slim) | `8000` | `127.0.0.1:8000` | `GET http://localhost:8000/healthz` | `./apps/api:/app/apps/api` (dev reload) | `postgres` (healthy), `redis` (healthy) |
| `worker` | Same Python image as `api` | — | None | `celery -A services.workers.celery_app inspect ping` | `./apps/api:/app/apps/api`, `./services:/app/services` | `postgres` (healthy), `redis` (healthy) |
| `scheduler` | Same Python image as `api` | — | None | Beat PID / schedule file check | `./services:/app/services`, `scheduler_data:/var/lib/celery` | `redis` (healthy) |
| `web` | `infrastructure/docker/web.Dockerfile` (Node 22-alpine) | `3000` | `127.0.0.1:3000` | `wget -qO- http://127.0.0.1:3000/` | `./apps/web:/app/apps/web`, `./packages:/app/packages` | `api` (healthy) |

### Environment Variables & Dev-Only Configuration
- All config lives in `.env` (gitignored) copied from `.env.example`.
- Dev defaults bind exposed ports strictly to `127.0.0.1`, enable FastAPI reload, and keep production secrets/LLM keys blank/optional in Phase 1.
- Production compose (`docker-compose.prod.yml`) and VPS deployment are intentionally excluded from Phase 1.

---

## 3. Database Foundation Design

- **Engine:** PostgreSQL 16 (`pgvector/pgvector:pg16`) with `vector` extension enabled by idempotent init SQL (`CREATE EXTENSION IF NOT EXISTS vector;`) and verified in Alembic baseline.
- **Roles (Per ADR-003):**
  - `contentos_migrator`: Database & schema owner used strictly by Alembic migrations and initialization scripts.
  - `contentos_app`: Non-superuser, `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`, granted `USAGE` on `public` and DML privileges (`SELECT, INSERT, UPDATE, DELETE` on non-ledger tables; future Phase 10 ledger tables will explicitly omit `DELETE`).
- **Session & Connection Lifecycle:**
  - `apps/api/src/contentos/infra/db.py` manages an async SQLAlchemy 2.x `AsyncEngine` (`pool_pre_ping=True`, explicit `pool_size`/`max_overflow`) and `async_sessionmaker(expire_on_commit=False)`.
  - `get_db_session()` yields a session per request with rollback on unhandled exceptions and explicit close.
  - Alembic connects synchronously/async via `DATABASE_MIGRATION_URL` (`contentos_migrator`).
- **Phase 1 Schema Scope:** Only infrastructure-level baseline metadata (`system_foundation_probes` or pure `alembic_version` + extension verification) is created in the baseline migration (`0001_phase1_foundation_baseline`). **No business tables** (`users`, `organizations`, `recommendations`, `invoices`, etc.) are created prematurely.
- **Phase 2 RLS Reservation:** Phase 2 will introduce `organization_memberships`, `workspace_memberships`, and `TenantContext` middleware binding `SELECT set_config('app.current_org_id', :org_id, true)` per transaction, `ENABLE` + `FORCE ROW LEVEL SECURITY` on every tenant table, and CI connection-pooling isolation tests. Phase 1 verifies only role creation (`NOBYPASSRLS`) and baseline connectivity.

---

## 4. API Foundation Design

- **Entrypoint & Lifespan (`apps/api/src/contentos/main.py`):** `create_app()` factory using FastAPI `lifespan` async context manager to initialize structured logging, validate settings, verify/warm engine & Redis pool handles, and cleanly dispose DB engines and close Redis connections on shutdown.
- **Configuration (`apps/api/src/contentos/infra/config.py`):** Pydantic v2 `BaseSettings` validating `APP_ENV`, `DATABASE_URL`, `DATABASE_MIGRATION_URL`, `REDIS_URL`, `CORS_ORIGINS`, `LOG_LEVEL`, and `SERVICE_NAME`. Missing required values raise `ValidationError` immediately on startup (fail-fast).
- **Middleware (`apps/api/src/contentos/infra/middleware.py`):**
  - `CorrelationIdMiddleware`: Reads/sanitizes `X-Correlation-ID` (or generates UUIDv4) and `X-Request-ID`, binds them to `structlog.contextvars`, attaches `X-Correlation-ID` to all responses, and clears context on completion.
- **Structured Logging (`apps/api/src/contentos/infra/logging.py`):** `structlog` JSON formatter emitting `timestamp`, `level`, `service`, `environment`, `correlation_id`, `request_id`, `job_id`, plus a recursive key/value redaction processor masking `password`, `token`, `secret`, `api_key`, `authorization`, `cookie`, and DSN credentials (`postgresql://user:***@...`).
- **Endpoints:**
  - `GET /healthz`: Liveness probe returning `200 {"status": "ok", "service": "contentos-api", "version": "..."}` with zero external I/O.
  - `GET /readyz`: Readiness probe executing `SELECT 1` + `pgvector` check on PostgreSQL and `PING` on Redis; returns `200` when all dependencies pass, or `503` with sanitized status (`"ok"` / `"unavailable"`) and zero credentials/connection strings.
  - `GET /api/v1/system/info`: Foundation router endpoint returning non-sensitive environment/capability metadata (`service`, `environment`, `api_version`, `planned_queues`).
- **Exception Handling:** Global handlers translating `HTTPException`, `RequestValidationError`, and unhandled `Exception` into a uniform RFC 7807-aligned JSON error envelope (`error_code`, `message`, `details`, `correlation_id`) without leaking stack traces in non-debug modes.

---

## 5. Frontend Foundation Design

- **Framework:** Next.js App Router (`apps/web`), React 19/18 compatible stable release, TypeScript with `"strict": true` (`noUncheckedIndexedAccess: true`), Tailwind CSS, and shadcn/ui-compatible component primitives (`clsx`, `tailwind-merge`, `class-variance-authority`, `lucide-react` icons, `components.json` convention).
- **App Structure:**
  - `src/app/layout.tsx`: Root HTML shell + error/loading boundary conventions.
  - `src/app/page.tsx`: Minimal Phase 1 development landing page identifying **ContentOS (Nightclub)**, stating Phase 1 foundation status, and rendering live backend `/healthz` + `/readyz` connectivity status with loading/error states.
  - `src/app/loading.tsx` & `src/app/error.tsx`: Global loading and error boundaries.
  - `src/lib/env.ts`: Validated environment helper (`NEXT_PUBLIC_API_BASE_URL` for browser, internal `API_INTERNAL_BASE_URL` for SSR, never hardcoding prod URLs or secrets).
  - `src/lib/api-client.ts`: Typed fetch wrapper consuming generated types from `@contentos/api-contracts` (`packages/api-contracts`), normalizing errors and propagating `X-Correlation-ID`.
- **Product UI Boundary:** No dashboards, onboarding forms, or Revenue OS views from `design.md` are implemented in Phase 1; `design.md` remains the authoritative structural contract for Phases 2–12.

---

## 6. Worker & Scheduler Design

- **Celery App (`services/workers/celery_app.py`):** Configured with Redis broker (`REDIS_URL`) and Redis result backend, JSON serialization only (`accept_content=["json"]`), UTC timezone, `acks_late=True`, `reject_on_worker_lost=True`, `task_track_started=True`, `worker_prefetch_multiplier=1`, `task_soft_time_limit=120`, `task_time_limit=180`, and exponential retry defaults.
- **Explicit Queue Routing (Preserving All 6 Planned Queues):**
  - `ingestion`, `analysis`, `ai_eval`, `analytics`, `notifications`, `finance_reminders` — declared via `kombu.Queue` with explicit `task_routes` mapping `contentos.tasks.<queue>.*` (plus `foundation.*` routed to `notifications` or `ingestion` for demonstration).
- **Demonstration Task (`services/workers/tasks/foundation.py`):**
  - `foundation.ping_health`: Safe, idempotent, non-business task logging structured JSON (`job_id`, `correlation_id`) and returning `{"status": "pong", "queue": ...}` for worker smoke/integration verification.
- **Scheduler (`services/scheduler/beat_schedule.py`):** Configures Celery Beat with persistent schedule file (`schedule_filename` on Docker volume) and an optional disabled-by-default/safe demonstration heartbeat (`foundation.ping_health`) so Beat starts, loads schedules cleanly, and never runs business ingestion or financial reminders.
- **Broker Persistence & Durability Notes:**
  - Development Redis enables `appendonly yes` (`appendfsync everysec`) and `maxmemory-policy noeviction` so Celery queues are not silently evicted under memory pressure.
  - `noeviction` prevents Redis LRU eviction, **not** hard-disk or single-node crash loss between `everysec` fsyncs; Phase 2+ critical workflows will persist job state and idempotency keys in PostgreSQL (`background_jobs`) as the durable record alongside Celery retries.
