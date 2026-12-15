# ContentOS — Consolidated Phase 1: Stage A Audit & Stage B Technical Design
## Creator Onboarding & Persona Engine

**Project:** ContentOS (`Nightclub`)  
**Consolidated Roadmap Phase:** Phase 1 — Creator Onboarding & Persona Engine *(Original Phase 3)*  
**Prior Baseline:** Consolidated Phase 0 (`b4470f49f2da88102460a45270b87dc4b8574079`)  
**Policy Constraints:** Local Ollama-first (`CLOUD_AI_ENABLED=false`), no paid AI cloud fallback, no unapproved model downloads, mandatory `FORCE ROW LEVEL SECURITY` + `contentos_app` (`NOBYPASSRLS`).

---

## Part 1 — Stage A Initial Audit Report

### 1.1 Existing Implementation & Reusable Components
- **Backend Core (`apps/api/src/contentos/core/`):** Complete multi-tenant auth, JWT `HS256` with `kid` rotation, `HttpOnly` refresh token family rotation, `Organization`, `Workspace`, `OrganizationMembership`, `WorkspaceMembership`, `Invitation`, append-only `AuditLog`, and centralized 7-role RBAC (`rbac.py`).
- **Database & RLS (`apps/api/alembic/versions/0001`–`0003`, `infra/rls.py`, `infra/tenant_context.py`):** `contentos_migrator` owns all tables; `contentos_app` runs with `NOSUPERUSER`/`NOBYPASSRLS`; `get_tenant_context` and `require_permission` bind transaction-local `app.current_user_id`, `app.current_org_id`, and `app.current_workspace_id` via `set_config(..., true)`.
- **Module Placeholders:** `contentos.intelligence` and `contentos.shared_ai` currently contain minimal `__init__.py` markers ready for domain packages (`intelligence/creators`, `intelligence/onboarding`, `intelligence/personas`, `shared_ai/gateway`, `shared_ai/embeddings`, `shared_ai/prompts`).
- **Frontend (`apps/web/src/`):** Next.js 15 App Router, Tailwind CSS, `AuthProvider` (`auth-context.tsx`), `AppShell` (`components/app-shell.tsx`), memory-only token `apiRequest` (`lib/api-client.ts`), `@contentos/api-contracts` OpenAPI TypeScript generator, and shared UI primitives (`Card`, `Button`, `Badge`, `Input`, `Label`). Notice `@tanstack/react-query` is specified in the tech stack and should be added to `apps/web/package.json`.

### 1.2 Local Ollama & Embedding Audit (Actual Environment State)
- **Ollama Binary:** Installed (`v0.34.2` on Windows host at `%LOCALAPPDATA%\Programs\Ollama`).
- **Installed Models Found on Disk (`%USERPROFILE%\.ollama\models\manifests`):**
  - `qwen3-coder:latest` (~18.56 GB LLM manifest present on disk).
  - **No local embedding model** (`nomic-embed-text`, `mxbai-embed-large`, `bge-m3`, etc.) is currently pulled on disk.
- **Runtime Reachability:** Ollama server (`127.0.0.1:11434` / `host.docker.internal:11434`) is not currently running/accessible in the execution sandbox.
- **Embedding Dimension Design Decision (ADR-010 Alignment):**
  - The architectural specification references `1536`-dimensional embeddings (and `implementation.md` allows benchmarked local Ollama dimensions `vector(N)`).
  - Because no embedding model is pulled yet and downloading models without owner approval is prohibited, `persona_versions.embedding` is kept as **`vector(1536)`** in migration `0004` (`OLLAMA_EMBEDDING_DIMENSIONS=1536`), paired with explicit metadata columns (`embedding_model`, `embedding_dimensions`, `embedding_status`).
  - `AIModelGateway.embed_texts()` enforces strict dimension validation (`len(vec) == settings.OLLAMA_EMBEDDING_DIMENSIONS`): it **never** pads, truncates, or silently stores mismatched vectors (`embedding_status="dimension_mismatch"` recorded instead), **never** falls back to paid cloud APIs (`CLOUD_AI_ENABLED=false`), and onboarding completes deterministically (`embedding=None, embedding_status="unavailable"`) whenever Ollama or the embedding model is absent.

### 1.3 Missing Functionality & Required Changes
- **Database (`0004_phase1_onboarding_persona.py`):** Add `creator_profiles`, `creator_onboarding_sessions` (for transactional step-by-step autosave, manual analytics import baseline, and idempotent completion tracking), `creator_personas`, and `persona_versions` (`UNIQUE(persona_id, version_number)`, `vector(1536)` + HNSW cosine index), all with mandatory `ENABLE` + `FORCE ROW LEVEL SECURITY`, `contentos_app` non-delete protection on immutable `persona_versions`, and `audit_logs` events.
- **RBAC (`core/permissions/rbac.py`):** Add explicit permissions: `creator:read`, `creator:write`, `persona:read`, `persona:write`, `persona:lock`, `persona:rollback`, `persona:ai_refine` mapped cleanly across `org_owner`, `org_admin`, `creator`, `manager` (full creator/persona), and `viewer`/`finance_manager` (read-only).
- **AI Gateway (`shared_ai/gateway.py`):** Centralized Ollama HTTP client (`/api/tags`, `/api/chat` structured JSON format, `/api/embed` / `/api/embeddings`), timeout/retry, Pydantic schema validation + 1 JSON repair attempt, prompt sanitization against prompt injection, correlation IDs, `CLOUD_AI_ENABLED=false` hard guard, and `AiTelemetry` metadata logging.
- **Backend APIs (`/api/v1/creators/*`, `/api/v1/personas/*`):** Full CRUD, onboarding start/get/save-step/validate-step/manual-analytics-import/complete (idempotent), active persona, preview, edit (creates immutable vN+1), lock/unlock fields, history, version diff compare, rollback (creates immutable vN+1 without deleting history), AI refinement preview (respecting `locked_fields`), and approve AI refinement.
- **Frontend UI:** `@tanstack/react-query` provider, persistent `OnboardingShell` (9 screens across all 8 categories under `/onboarding/*` plus resume link on `/app`), and `/app/persona/*` pages (`Overview`, `Editor`, `History & Diff & Rollback`).

---

## Part 2 — Stage B Architecture & UI/UX Technical Design

### 2.1 Database Schema (`0004_phase1_onboarding_persona`)

```text
creator_profiles (tenant + workspace scoped, RLS)
  ├── id (UUID PK)
  ├── organization_id (FK -> organizations.id)
  ├── workspace_id (FK -> workspaces.id)
  ├── user_id (FK -> users.id, nullable)
  ├── display_name, brand_name, primary_language, secondary_languages (JSONB)
  ├── country_code, target_geographies (JSONB), primary_platform, active_platforms (JSONB)
  ├── instagram_username, youtube_channel_handle
  ├── onboarding_status ('not_started' | 'in_progress' | 'completed')
  ├── current_step (1..9), onboarding_completed_at
  └── deleted_at, created_at, updated_at

creator_onboarding_sessions (tenant + workspace scoped, RLS)
  ├── id (UUID PK), organization_id, workspace_id, creator_id (FK -> creator_profiles.id, UNIQUE active per creator)
  ├── current_step (INT), completed_steps (JSONB list[int])
  ├── step_payloads (JSONB keyed by step 1..7), manual_import_baseline (JSONB nullable)
  ├── completion_idempotency_key (VARCHAR nullable, UNIQUE per creator_id)
  ├── status ('in_progress' | 'completed'), last_saved_at
  └── created_at, updated_at

creator_personas (tenant + workspace scoped, RLS)
  ├── id (UUID PK), organization_id, workspace_id, creator_id (FK -> creator_profiles.id, UNIQUE)
  ├── active_version_id (FK -> persona_versions.id DEFERRABLE INITIALLY DEFERRED)
  ├── locked_fields (JSONB list[str] — canonical section/field paths e.g. 'niche.topics_to_avoid', 'identity.primary_language')
  ├── is_active (BOOL DEFAULT true)
  └── created_at, updated_at

persona_versions (immutable tenant + workspace scoped, RLS, UPDATE & DELETE revoked from contentos_app)
  ├── id (UUID PK), organization_id, workspace_id, persona_id (FK -> creator_personas.id)
  ├── version_number (INT, UNIQUE(persona_id, version_number))
  ├── onboarding_raw (JSONB), identity_data (JSONB), niche_data (JSONB), audience_data (JSONB)
  ├── style_data (JSONB), personality_data (JSONB), constraints_data (JSONB), goals_data (JSONB)
  ├── competitors_data (JSONB), performance_baseline (JSONB), locked_fields_snapshot (JSONB)
  ├── summary_text (TEXT), change_summary (TEXT), source_reason ('ONBOARDING' | 'MANUAL' | 'AI_REFINED' | 'ROLLBACK')
  ├── model_metadata (JSONB), ai_refinement_diff (JSONB nullable)
  ├── embedding (VECTOR(1536) nullable), embedding_model, embedding_dimensions, embedding_status
  └── created_by_user_id (FK -> users.id), created_at
```

### 2.2 Persona Versioning, Locking & Refinement Rules
1. **Immutability:** `persona_versions` has `UPDATE` and `DELETE` revoked from `contentos_app`. Every edit, AI-refinement approval, or rollback inserts `version_number = MAX(version_number) + 1` under `SELECT ... FOR UPDATE` on the parent `creator_personas` row and updates `creator_personas.active_version_id`.
2. **Idempotent Completion:** Submitting `/api/v1/creators/onboarding/complete` with an `idempotency_key` (or repeating completion on an already-completed onboarding session) returns the existing `CreatorPersona` & `PersonaVersion v1` without duplicating versions.
3. **Field-Level Lock Protection:** Locked field keys (`"identity.*"`, `"niche.primary_niche"`, `"niche.topics_to_avoid"`, `"audience.*"`, `"style.*"`, `"personality.*"`, `"constraints.*"`, `"goals.*"`, `"competitors.*"`) are enforced inside `PersonaService`:
   - `request_ai_refinement_preview` strips/blocks locked keys before displaying any proposed diff.
   - `approve_ai_refinement` re-verifies `locked_fields` server-side before creating the new `AI_REFINED` version so locked fields **cannot** be altered even by crafted payloads.
   - `rollback_persona` restores historical sections **while preserving currently locked fields** unless explicitly unlocked first, and always creates a new version (`source_reason="ROLLBACK"`).

### 2.3 API Contract Summary (`/api/v1/creators/*` & `/api/v1/personas/*`)
- `POST /api/v1/creators/profile` / `GET /api/v1/creators/profile` / `PATCH /api/v1/creators/profile`
- `POST /api/v1/creators/onboarding/start` / `GET /api/v1/creators/onboarding`
- `PUT /api/v1/creators/onboarding/steps/{step_key}` (saves + validates step `creator-info | niche | audience | content-preferences | platforms | goals` or navigation `welcome`)
- `POST /api/v1/creators/onboarding/steps/{step_key}/validate`
- `POST /api/v1/creators/onboarding/platforms/manual-import` (validates CSV/JSON <= 2 MB, parses column mapping preview, rejects malformed or active HTML/script payloads, stores sanitized `manual_import_baseline` without fabricating missing values)
- `POST /api/v1/creators/onboarding/complete` (idempotent transactional creation of `CreatorPersona` + `PersonaVersion v1` + deterministic summary + optional Ollama embedding)
- `GET /api/v1/personas/active` / `GET /api/v1/personas/preview` / `PATCH /api/v1/personas/active` (creates immutable `MANUAL` vN+1)
- `POST /api/v1/personas/active/lock` / `POST /api/v1/personas/active/unlock`
- `GET /api/v1/personas/active/history` / `GET /api/v1/personas/active/compare?from_version=1&to_version=2`
- `POST /api/v1/personas/active/rollback` (creates immutable `ROLLBACK` vN+1)
- `POST /api/v1/personas/active/ai-refinement/preview` & `POST /api/v1/personas/active/ai-refinement/approve`

### 2.4 Frontend 9-Screen Onboarding & Persona Navigation
- **Onboarding Wizard (`/onboarding/*`):**
  1. `/onboarding/welcome` (Step 1)
  2. `/onboarding/creator-info` (Step 2)
  3. `/onboarding/niche` (Step 3)
  4. `/onboarding/audience` (Step 4)
  5. `/onboarding/content-preferences` (Step 5: Content Style 1–5 ranker + Personality + Production Constraints)
  6. `/onboarding/platforms` (Step 6: Official Connector Availability Cards + Functional Manual CSV/JSON Upload & Column Preview + Competitors/Inspirations)
  7. `/onboarding/goals` (Step 7)
  8. `/onboarding/persona-review` (Step 8: Deterministic/Ollama Preview, Inline Section Edit, Field Lock/Unlock, Approve & Activate)
  9. `/onboarding/complete` (Step 9: Completion Summary, Version Badge, Embedding Status, Go to Dashboard)
- **Persona Management (`/app/persona/*`):**
  - `/app/persona` (Active Persona Overview, Lock Toggles, AI Refinement Diff Modal + Ollama Degraded Notice when offline)
  - `/app/persona/edit` (Full Sectioned Persona Editor saving new immutable `PersonaVersion`)
  - `/app/persona/history` (Immutable Version Timeline, Field-by-Field Diff Comparison, Rollback with Confirmation)
