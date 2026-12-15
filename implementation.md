# ContentOS — Master Implementation Blueprint (`implementation.md`)

**Organization:** Nightclub  
**Project Status:** Consolidated Phase 1 — Creator Onboarding & Persona Engine In Progress (Consolidated Phase 0 Complete at `b4470f4`)  
**Target Hosting:** Hostinger KVM 4 VPS (pending live hardware verification)  
**Architecture Style:** Multi-Tenant Modular Monolith + Asynchronous Worker Queues  

---

## 1. Executive Summary

ContentOS is a multi-tenant AI-powered **Creator Intelligence & Revenue Operating System** built initially for Nightclub's internal creator roster and architected for commercial SaaS expansion. It unifies two primary product modules on a shared multi-tenant core:

1. **Module A — Content Intelligence OS:** Continuously ingests authorized trend signals (default 144-hour / 6-day window), normalizes engagement per platform, clusters topics with `pgvector`, filters ~1,000 candidates down to **100** via the configurable **Decision Engine** (`Jev/Jeff` provider-agnostic adapter), independently evaluates **all 100** candidates via the **Validator Sub-Agent** (0–10 rubric, strict `> 5.0` gate), delivers up to a **Daily Top 10** recommendation feed, supports original multi-language content drafting (e.g., Telugu tech storytelling), and learns creator-specific affinities from normalized post-publication performance.
2. **Module B — Revenue OS:** Manages Brand & Agency CRM, Contacts, flexible Sponsorship Deal pipelines, Deliverables, immutable Indian GST-compliant Invoicing (`CGST`/`SGST`/`IGST`, inclusive/exclusive, GST & non-GST creators, Credit Notes) using exact `Decimal` arithmetic, a source-of-truth Payment Ledger (cash received, TDS deducted, partial payments, reversals), idempotent Payment Reminders (creator notifications + drafts by default; opt-in external sending), and strictly separated financial analytics & historical forecasting.

**Core Guardrail:** ContentOS never fabricates engagement metrics, never guarantees virality, never scrapes platforms in violation of TOS, never exposes cross-tenant data, and never runs expensive LLMs on unfiltered raw ingestion streams.

---

## 2. Functional & Non-Functional Requirements

### 2.1 Functional Requirements Summary

| Domain | Key Capabilities |
|---|---|
| **Core Platform** | Email/password + OAuth auth, Organizations & Workspaces, 7-role RBAC, Creator Profiles, Social Accounts, Subscription Entitlements & Metering (billing deferred to Phase 12), Notifications, Immutable Audit Logs, System Settings. |
| **Onboarding & Persona** | 8-category structured questionnaire (Identity, Niche, Audience, Style with priorities, Personality, Production Constraints, Goals, Competitors/Inspirations), versioned `CreatorPersona` with manual override locking and `pgvector` embeddings. |
| **Discovery & Trends** | `ContentSourceAdapter` plugin architecture, capability manifests, configurable freshness windows (`6h`, `12h`, `24h`, `3d`, `6d` default), URL/hash deduplication, intra-platform normalization, velocity scoring, clustering. |
| **Decision & Validation** | Mandatory 1,000 → 100 (Decision Engine / Jev-Jeff) → **all 100** evaluated by Validator (`0–10`, strict `> 5.0` gate) → Top ≤10 (honest `<10` return with shortfall reason). |
| **Content Workspace** | Topic research with cited evidence, hooks, outlines, original scripts adapted to creator language/tone, CTA suggestions, Content Calendar, Publication tracking, anti-copying rules. |
| **Continuous Learning** | Published metric sync/import, learning from hook structures, storytelling formats, language, duration, topic categories, retention, shares, saves, audience-normalized engagement, and historical baselines; human-approved scoring updates. |
| **Revenue OS** | Brands, Agencies, Contacts, Deals (flexible stages + Cancelled/Disputed/Partially Paid/Overdue), Deliverables, immutable GST Invoices & Credit Notes, Payment Ledger (cash vs TDS, partial payments, reversals), idempotent Reminders, Revenue Reports & Forecasts. |

### 2.2 Non-Functional Requirements

| Category | Target |
|---|---|
| **Tenant Isolation** | Zero cross-tenant leakage; enforced via backend `TenantContext` + scoped repositories + **mandatory PostgreSQL RLS (`ENABLE` + `FORCE ROW LEVEL SECURITY`, `NOBYPASSRLS`)** for API requests and Celery workers. |
| **Financial Accuracy** | Exact `NUMERIC(14,2)` in DB and `decimal.Decimal` (`ROUND_HALF_UP`) in Python; zero floats in money paths. |
| **API Latency** | P95 < 250ms for standard CRUD/dashboard reads; heavy AI generation executed asynchronously or streamed via SSE. |
| **Availability & Recovery** | Single-VPS graceful restart recovery (`acks_late=True`, distributed locks); automated encrypted daily DB backups + verified restore procedure. |
| **Cost & Resource Control** | Local Ollama-first inference (zero mandatory cloud AI spend); multi-stage deterministic pre-filtering before LLM calls; per-tenant token/request ceilings; 1–2h recommendation snapshot caching. |
| **Observability** | Structured JSON logs with `correlation_id`, `organization_id`, `job_id`; zero credential/PII/private-financial logging. |

---

## 3. Technology Stack & Architecture Decisions

| Layer | Selected Technology | Rationale |
|---|---|---|
| **Frontend** | Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, React Hook Form, Zod, Recharts | Strong SSR + interactive dashboard ergonomics, schema-driven forms, type-safe OpenAPI integration. |
| **Backend API** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (async), Alembic | Unified Python ecosystem across web API, Celery workers, data pipelines, and AI orchestration. |
| **Database & Vector** | PostgreSQL 16 + `pgvector` | Single ACID + vector engine; avoids extra vector DB RAM overhead on VPS. |
| **Queue & Cache** | Redis 7 + Celery + Persistent Beat (`celery-redbeat` / DB Beat) | Mature retry/backoff, dedicated queue routing, distributed locks, rate-limit counters. |
| **AI Gateway & Agents** | Local **Ollama** (default) + Provider-Agnostic Gateway (LiteLLM / Ollama adapter; cloud providers disabled by default) + LangGraph | Zero paid API keys required by default; decouples code from any single model; enables `Jev/Jeff` plug-in without rewrites. |
| **Object Storage** | S3-compatible bucket (Cloudflare R2 / Backblaze B2 / AWS S3) | Offloads contracts, generated invoice PDFs, and encrypted DB backups from VPS disk. |
| **Reverse Proxy & TLS** | Caddy (preferred for automatic Let's Encrypt HTTPS) or Nginx + Certbot | Minimal memory footprint, clean security headers, rate-limiting support. |

See [docs/architecture/decisions.md](file:///c:/Users/mcsr8/Desktop/contentos/docs/architecture/decisions.md) for full ADRs (ADR-001 through ADR-009).

---

## 4. Repository Structure

```text
contentos/
├── apps/
│   ├── web/                        # Next.js App Router frontend
│   │   ├── src/app/                # Public, Onboarding, App, Admin routes
│   │   ├── src/components/         # Feature & layout components
│   │   ├── src/hooks/              # TanStack Query hooks
│   │   └── src/lib/                # API client, Zod schemas, auth helpers
│   └── api/                        # FastAPI modular monolith
│       ├── alembic/                # DB migrations
│       └── src/contentos/
│           ├── core/               # Auth, orgs, workspaces, RBAC, audit, settings
│           ├── intelligence/       # Onboarding, persona, discovery, trends, decision, validator, workspace, learning
│           ├── revenue/            # CRM, deals, deliverables, GST/invoices, payments, reminders, analytics
│           ├── shared_ai/          # AI gateway, LangGraph graphs, embeddings, scoring, budgets
│           ├── connectors/         # ContentSourceAdapter & platform implementations
│           └── infra/              # DB session, RLS context, Redis, S3, logging, telemetry
├── services/
│   ├── workers/                    # Celery app & queue-routed task entrypoints
│   └── scheduler/                  # Celery Beat schedule definitions
├── packages/
│   └── api-contracts/              # Generated OpenAPI JSON & TypeScript types
├── infrastructure/
│   ├── docker/                     # Dockerfiles (api, web, worker)
│   ├── proxy/                      # Caddyfile / Nginx configs
│   ├── monitoring/                 # Lightweight Prometheus/metrics/alert rules
│   └── scripts/                    # Backup, restore, VPS verification scripts
├── docs/                           # Architecture, feasibility, security, phases, capacity
├── tests/                          # Unit, integration, security (IDOR), AI eval, E2E
├── docker-compose.yml              # Local dev stack
├── docker-compose.prod.yml         # Hostinger KVM 4 production stack
├── .env.example
├── README.md
├── implementation.md
├── design.md
└── ContentOS_Architecture.html
```

*Consolidation note:* `packages/shared-types` and `packages/ui` from the initial sketch are folded into `packages/api-contracts` and `apps/web/src/components/ui` until a second frontend client justifies extra workspace packages.

---

## 5. Multi-Tenancy & RBAC Design

### 5.1 Tenant Ownership Model
- **Organization:** Top-level billing and legal entity (e.g., *Nightclub*, or an independent creator's studio).
- **Workspace:** Operational boundary inside an Organization (e.g., *Nightclub Main Roster*, *Creator Sub-brand*). Every creator profile, recommendation feed, script, brand deal, and invoice belongs to `(organization_id, workspace_id)`.
- **Shared Global Catalog Exception:** `content_sources`, `source_connectors`, `discovered_content`, and `content_metrics_snapshots` are **platform-wide shared ingestion tables** (read-only to tenants; populated by system workers) so 100 creators don't redundantly ingest the same YouTube video 100 times. Tenant-specific evaluations (`trend_scores` personalized component, `decision_runs`, `validation_results`, `recommendations`) are strictly tenant-owned.

### 5.2 Backend & Worker Tenant Enforcement (Mandatory RLS)
1. **API Request Context:** Authenticated requests carry a short-lived JWT (`sub`, `session_id`) or secure session cookie. Active workspace context (`X-Workspace-Id` header or URL scope) is **verified against `organization_memberships` and `workspace_memberships`** on every request. Client-supplied `organization_id` is never trusted without server-side membership verification.
2. **Database Roles & `FORCE ROW LEVEL SECURITY`:**
   - Schema migrations run under a dedicated owner role (`contentos_migrator`).
   - All runtime API and Celery queries execute under a non-superuser, non-owner role (`contentos_app`) configured with `NOBYPASSRLS` and with `DELETE` revoked on financial ledger tables (`invoices`, `credit_notes`, `payments`, `financial_audit_events`).
   - Every tenant-owned table executes `ALTER TABLE ... ENABLE ROW LEVEL SECURITY;` and `ALTER TABLE ... FORCE ROW LEVEL SECURITY;`.
3. **Connection-Pooling Safety:** Both FastAPI (`get_tenant_db()`) and tenant-scoped Celery workers (`tenant_db_session(org_id, ws_id)`) open a transaction and immediately execute parameterized `SELECT set_config('app.current_org_id', :org_id, true)` and `SELECT set_config('app.current_workspace_id', :ws_id, true)`. Because `is_local=true` binds exclusively to the current transaction, pooled connections reset automatically at `COMMIT`/`ROLLBACK` and cannot bleed tenant state across requests. RLS policies fail closed using `NULLIF(current_setting('app.current_org_id', true), '')::uuid` (unset context matches 0 rows).
4. **Celery Worker Validation:** Tenant-scoped Celery jobs (`ai_eval`, `analytics`, `finance_reminders`, tenant `notifications`) carry explicit `(organization_id, workspace_id)` IDs, verify the organization/workspace is active (not deleted/suspended) before execution, and bind `TenantContext` inside `tenant_db_session`. Global catalog ingestion (`discovered_content`) runs under a restricted system ingestion service boundary with no access to tenant-private tables.

### 5.3 Role & Permission Matrix

- **Organization-Level Roles (`organization_memberships`):** `org_owner`, `org_admin`, `finance_manager`, `member` (base org membership granting access only to explicitly assigned workspaces).
- **Workspace-Level Roles (`workspace_memberships`):** `creator`, `manager`, `viewer`. (`org_owner` and `org_admin` hold implicit administrative visibility across workspaces in their organization; `finance_manager` holds org-wide financial visibility).
- **System Role (`users.is_platform_admin`):** Platform operator flag evaluated outside tenant memberships; cannot read tenant private deals, scripts, or invoices without an audited support grant.

| Role | Scope | Core/Team | Intelligence & Workspace | Revenue CRM & Deals | Invoices, GST & Payments | Admin & Ops |
|---|---|---|---|---|---|---|
| `platform_admin` | System | All (audited) | Connector health & AI eval | No private deal reads unless explicit support grant | No | Full system ops |
| `org_owner` | Organization | Full + Billing/Delete | Full | Full | Full + Auto-send opt-in | Org audit logs |
| `org_admin` | Organization | Manage members/roles | Full | Full | Full | Org audit logs |
| `creator` | Workspace | Read team | Full (own/assigned) | Read/Create deals (configurable) | Read summary (optional) | None |
| `manager` | Workspace | Invite viewers/creators | Review/Plan/Calendar | Full CRM & Deals | Draft invoices / View | None |
| `finance_manager` | Organization | Read team | Read-only | Full Deals | Full GST, Invoices, Payments, Reminders | Financial audit |
| `viewer` | Workspace | Read-only | Read-only | Read-only (non-financial) | Denied by default | None |

---

## 6. Database Design (PostgreSQL 16 + `pgvector`)

### 6.1 Global Conventions
- **Primary Keys:** `UUID` (UUIDv7 preferred for time-ordered B-tree index locality).
- **Audit Columns:** `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `created_by UUID REFERENCES users(id)`, `updated_by UUID REFERENCES users(id)`.
- **Soft Deletion:** `deleted_at TIMESTAMPTZ NULL` on non-ledger business entities (`organizations`, `creator_profiles`, `brands`, `agencies`, `sponsorship_deals`, `content_drafts`). **Financial ledgers (`invoices`, `credit_notes`, `payments`, `financial_audit_events`) are NEVER hard-deleted or silently soft-deleted**—issued invoices are immutable; reversals/adjustments require formal `credit_notes`, `REVERSAL`/`REFUND` payment rows, or audited `CANCELLED` transitions.
- **RLS Requirement:** Every table containing `organization_id` (all tenant-owned tables across Core, Intelligence, Revenue, and tenant telemetry) enforces `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` with fail-closed `app.current_org_id` policies.
- **Consolidation Notes:**
  - `roles` and `permissions` are modeled as enum-backed roles on `organization_memberships` and `workspace_memberships` rather than over-normalized dynamic RBAC join tables in MVP.
  - `notifications` and `notification_events` are consolidated into `notifications` (in-app state) + `notification_deliveries` (channel dispatch status).

### 6.2 Core Platform Schema

| Table | Key Columns | Constraints & Indexes |
|---|---|---|
| `users` | `id (PK)`, `email (CITEXT, UNIQUE)`, `password_hash`, `full_name`, `is_active`, `is_platform_admin`, `mfa_enabled`, `last_login_at` | `UNIQUE(email)` where `deleted_at IS NULL` |
| `user_sessions` | `id (PK)`, `user_id (FK)`, `refresh_token_hash`, `ip_hash`, `user_agent`, `expires_at`, `revoked_at` | Index `(user_id, revoked_at)` |
| `organizations` | `id (PK)`, `name`, `slug (UNIQUE)`, `gstin (nullable)`, `state_code (nullable)`, `default_currency (CHAR(3))`, `owner_user_id (FK)` | `UNIQUE(slug)` |
| `workspaces` | `id (PK)`, `organization_id (FK)`, `name`, `slug`, `timezone`, `is_default` | `UNIQUE(organization_id, slug)`; `UNIQUE(organization_id, id)` for composite FK |
| `organization_memberships` | `id (PK)`, `organization_id (FK)`, `user_id (FK)`, `role (ENUM: org_owner/org_admin/finance_manager/member)`, `status` | `UNIQUE(organization_id, user_id)`; Mandatory RLS |
| `workspace_memberships` | `id (PK)`, `organization_id (FK)`, `workspace_id (FK)`, `user_id (FK)`, `role (ENUM: creator/manager/viewer)`, `status` | `UNIQUE(workspace_id, user_id)`; Composite FK `(organization_id, workspace_id)` → `workspaces`; FK `(organization_id, user_id)` → `organization_memberships`; Mandatory RLS |
| `creator_profiles` | `id (PK)`, `organization_id (FK)`, `workspace_id (FK)`, `user_id (FK, nullable)`, `display_name`, `brand_name`, `primary_language`, `secondary_languages (TEXT[])`, `country_code`, `primary_platform`, `onboarding_completed_at` | Index `(organization_id, workspace_id)` |
| `social_accounts` | `id (PK)`, `organization_id (FK)`, `creator_id (FK)`, `platform (ENUM)`, `external_account_id`, `username`, `account_type`, `connection_mode (OAUTH/MANUAL)`, `sync_status`, `last_synced_at` | `UNIQUE(organization_id, platform, external_account_id)` |
| `integration_credentials` | `id (PK)`, `organization_id (FK)`, `social_account_id (FK)`, `provider`, `encrypted_access_token (BYTEA)`, `encrypted_refresh_token (BYTEA)`, `token_key_version`, `scopes (TEXT[])`, `expires_at` | Never exposed via API serializers |
| `subscriptions` | `id (PK)`, `organization_id (FK, UNIQUE)`, `plan_code`, `status`, `trial_ends_at`, `current_period_end` | Deferred billing activation |
| `entitlement_usage` | `id (PK)`, `organization_id (FK)`, `period_start`, `metric_key`, `limit_value`, `used_value` | `UNIQUE(organization_id, period_start, metric_key)` |
| `audit_logs` | `id (PK)`, `organization_id (FK, nullable)`, `actor_user_id (FK, nullable)`, `action`, `resource_type`, `resource_id`, `metadata (JSONB)`, `correlation_id`, `ip_address`, `created_at` | Append-only; index `(organization_id, created_at DESC)` |

### 6.3 Content Intelligence Schema

| Table | Key Columns | Constraints & Indexes |
|---|---|---|
| `creator_personas` | `id (PK)`, `organization_id (FK)`, `creator_id (FK, UNIQUE)`, `active_version_id (FK)`, `locked_fields (TEXT[])` | `locked_fields` prevents AI overwrites |
| `persona_versions` | `id (PK)`, `organization_id (FK)`, `persona_id (FK)`, `version_number (INT)`, `onboarding_raw (JSONB)`, `identity_data (JSONB)`, `niche_data (JSONB)`, `audience_data (JSONB)`, `style_data (JSONB)`, `personality_data (JSONB)`, `constraints_data (JSONB)`, `goals_data (JSONB)`, `competitors_data (JSONB)`, `performance_baseline (JSONB)`, `embedding (vector(N))` *(sized to benchmarked local Ollama embedding model, e.g. 768/1024)*, `source_reason (MANUAL/AI_REFINED)` | `UNIQUE(persona_id, version_number)`; HNSW index on `embedding` |
| `content_sources` | `id (PK)`, `platform (ENUM)`, `name`, `connector_type`, `capabilities (JSONB)`, `is_enabled`, `rate_limit_config (JSONB)` | Global catalog |
| `source_watchlists` | `id (PK)`, `organization_id (FK, nullable)`, `source_id (FK)`, `query_or_channel_ref`, `niche_tag`, `poll_interval_minutes`, `last_polled_at`, `cursor` | Shared + tenant-added watchlists |
| `discovery_runs` | `id (PK)`, `source_id (FK)`, `status`, `started_at`, `finished_at`, `items_fetched`, `items_new`, `quota_units_used`, `error_summary` | Index `(source_id, started_at DESC)` |
| `discovered_content` | `id (PK)`, `source_id (FK)`, `platform`, `external_id`, `canonical_url`, `content_hash`, `title`, `summary`, `language`, `topic_tags (TEXT[])`, `author_name`, `author_audience_size (BIGINT NULL)`, `published_at`, `discovered_at`, `last_observed_at`, `raw_metadata (JSONB)`, `embedding (vector(N))` *(local embedding dims)*, `is_duplicate_of (FK NULL)` | `UNIQUE(platform, external_id)`; `UNIQUE(canonical_url)`; HNSW index on `embedding`; index `(published_at DESC)` |
| `content_metrics_snapshots` | `id (PK)`, `discovered_content_id (FK)`, `observed_at`, `views (BIGINT NULL)`, `likes (BIGINT NULL)`, `comments (BIGINT NULL)`, `shares (BIGINT NULL)`, `engagement_velocity (NUMERIC(12,4) NULL)`, `metric_completeness (NUMERIC(3,2))`, `evidence_confidence (NUMERIC(3,2))` | Index `(discovered_content_id, observed_at DESC)` |
| `topic_clusters` | `id (PK)`, `cluster_label`, `summary`, `centroid_embedding (vector(N))`, `platforms_present (TEXT[])`, `saturation_score (NUMERIC(5,4))`, `window_hours`, `computed_at` | Index `(computed_at DESC)` |
| `scoring_versions` | `id (PK)`, `version_tag (UNIQUE)`, `weights (JSONB)`, `is_active`, `evaluation_summary (JSONB)`, `approved_by (FK)`, `activated_at` | One active default per environment |
| `decision_runs` | `id (PK)`, `organization_id (FK)`, `creator_id (FK)`, `persona_version_id (FK)`, `scoring_version_id (FK)`, `window_hours`, `candidate_pool_count`, `shortlist_count`, `model_provider`, `model_name`, `status`, `created_at` | Index `(organization_id, creator_id, created_at DESC)` |
| `trend_scores` | `id (PK)`, `decision_run_id (FK)`, `organization_id (FK)`, `discovered_content_id (FK)`, `topic_cluster_id (FK NULL)`, `feature_values (JSONB)`, `total_score (NUMERIC(6,4))`, `rank_position (INT)`, `explanation (TEXT)` | `UNIQUE(decision_run_id, discovered_content_id)` |
| `validation_results` | `id (PK)`, `decision_run_id (FK)`, `organization_id (FK)`, `discovered_content_id (FK)`, `validator_model`, `prompt_version`, `score (NUMERIC(4,2))`, `approved (BOOL)`, `confidence (NUMERIC(4,3))`, `reasons (JSONB)`, `risks (JSONB)`, `recommended_angle (TEXT)`, `raw_response (JSONB)` | Index `(decision_run_id, approved, score DESC)` |
| `recommendation_snapshots` | `id (PK)`, `organization_id (FK)`, `creator_id (FK)`, `decision_run_id (FK)`, `generated_at`, `expires_at`, `eligible_count`, `shortfall_reason (TEXT NULL)` | Index `(organization_id, creator_id, generated_at DESC)` |
| `recommendations` | `id (PK)`, `snapshot_id (FK)`, `organization_id (FK)`, `creator_id (FK)`, `discovered_content_id (FK)`, `validation_result_id (FK)`, `rank (INT)`, `topic_title`, `short_description`, `suggested_angle`, `suggested_hook`, `storytelling_approach`, `recommended_language`, `estimated_effort`, `selection_reason`, `confidence_level`, `user_status (ACTIVE/SAVED/DISMISSED/PLANNED/PUBLISHED)` | `CHECK(rank BETWEEN 1 AND 10)` |
| `content_drafts` | `id (PK)`, `organization_id (FK)`, `workspace_id (FK)`, `creator_id (FK)`, `recommendation_id (FK NULL)`, `persona_version_id (FK)`, `title`, `target_platform`, `language`, `hook_structure_tag`, `storytelling_format`, `topic_category`, `target_duration_seconds`, `status (IDEA/RESEARCH/OUTLINE/SCRIPTING/READY/SCHEDULED/PUBLISHED)`, `research_notes (JSONB)`, `hooks (JSONB)`, `outline (JSONB)`, `script_body (TEXT)`, `cta_options (JSONB)`, `scheduled_for (TIMESTAMPTZ NULL)` | Index `(organization_id, creator_id, status)`; Mandatory RLS |
| `content_publications` | `id (PK)`, `organization_id (FK)`, `creator_id (FK)`, `draft_id (FK NULL)`, `recommendation_id (FK NULL)`, `social_account_id (FK NULL)`, `platform`, `external_post_id`, `post_url`, `published_at`, `content_format`, `language`, `topic_category`, `hook_structure_tag`, `storytelling_format`, `duration_seconds`, `audience_size_at_publish (BIGINT NULL)` | Index `(organization_id, creator_id, published_at DESC)`; Mandatory RLS |
| `publication_metrics` | `id (PK)`, `organization_id (FK)`, `publication_id (FK)`, `captured_at`, `video_age_hours`, `data_source (API/MANUAL)`, `views`, `likes`, `comments`, `shares`, `saves`, `reach`, `watch_time_minutes`, `avg_retention_pct`, `followers_gained`, `engagement_per_follower (NUMERIC(10,6) NULL)`, `save_rate (NUMERIC(8,6) NULL)`, `share_rate (NUMERIC(8,6) NULL)`, `normalized_performance_ratio (NUMERIC(8,4))` | Index `(publication_id, captured_at DESC)`; Mandatory RLS |
| `performance_feedback` | `id (PK)`, `organization_id (FK)`, `creator_id (FK)`, `publication_id (FK)`, `recommendation_id (FK NULL)`, `baseline_views`, `baseline_retention_pct`, `outcome_tier (UNDERPERFORMED/BASELINE/OUTPERFORMED)`, `signal_breakdown (JSONB)`, `notes`, `evaluated_at` | Feeds creator-specific affinity + scoring review; Mandatory RLS |
| `creator_learning_affinities` | `id (PK)`, `organization_id (FK)`, `creator_id (FK)`, `dimension (HOOK/STORYTELLING/LANGUAGE/DURATION_BUCKET/TOPIC_CATEGORY)`, `dimension_value`, `sample_count (INT)`, `avg_normalized_ratio (NUMERIC(8,4))`, `avg_retention_pct (NUMERIC(5,2) NULL)`, `avg_save_share_rate (NUMERIC(8,6) NULL)`, `confidence_score (NUMERIC(4,3))`, `updated_at` | `UNIQUE(creator_id, dimension, dimension_value)`; Mandatory RLS |

### 6.4 Revenue OS Schema

| Table | Key Columns | Constraints & Indexes |
|---|---|---|
| `brands` | `id (PK)`, `organization_id (FK)`, `workspace_id (FK)`, `name`, `industry`, `website`, `gstin`, `billing_address`, `state_code`, `notes` | `UNIQUE(organization_id, lower(name))` where `deleted_at IS NULL` |
| `agencies` | `id (PK)`, `organization_id (FK)`, `workspace_id (FK)`, `name`, `gstin`, `billing_address`, `default_payment_terms_days`, `notes` | Index `(organization_id, name)` |
| `contacts` | `id (PK)`, `organization_id (FK)`, `brand_id (FK NULL)`, `agency_id (FK NULL)`, `full_name`, `role_title`, `email`, `phone`, `is_primary` | Index `(organization_id, email)` |
| `sponsorship_deals` | `id (PK)`, `organization_id (FK)`, `workspace_id (FK)`, `creator_id (FK)`, `brand_id (FK)`, `agency_id (FK NULL)`, `primary_contact_id (FK NULL)`, `title`, `stage (ENUM)`, `deal_value (NUMERIC(14,2))`, `currency (CHAR(3))`, `gst_applicable (BOOL)`, `gst_mode (EXCLUSIVE/INCLUSIVE/NONE)`, `gst_rate (NUMERIC(5,2))`, `payment_terms_days (INT)`, `contract_date`, `campaign_start`, `campaign_end`, `revenue_category`, `contract_file_key`, `notes` | Index `(organization_id, stage)` |
| `deal_deliverables` | `id (PK)`, `organization_id (FK)`, `deal_id (FK)`, `title`, `platform`, `format`, `due_date`, `status (PENDING/IN_PROGRESS/SUBMITTED/APPROVED/PUBLISHED)`, `published_url` | Index `(deal_id)` |
| `invoices` | `id (PK)`, `organization_id (FK)`, `workspace_id (FK)`, `deal_id (FK NULL)`, `brand_id (FK)`, `agency_id (FK NULL)`, `invoice_number`, `issue_date`, `due_date`, `status (DRAFT/ISSUED/PARTIALLY_PAID/PAID/OVERDUE/CANCELLED/DISPUTED)`, `creator_is_gst_registered (BOOL)`, `tax_type (NONE/CGST_SGST/IGST)`, `tax_pricing_mode (EXCLUSIVE/INCLUSIVE)`, `subtotal_amount (NUMERIC(14,2))`, `cgst_amount (NUMERIC(14,2))`, `sgst_amount (NUMERIC(14,2))`, `igst_amount (NUMERIC(14,2))`, `total_amount (NUMERIC(14,2))`, `credit_notes_applied (NUMERIC(14,2) DEFAULT 0)`, `cash_received_total (NUMERIC(14,2) DEFAULT 0)`, `tds_deducted_total (NUMERIC(14,2) DEFAULT 0)`, `balance_due (NUMERIC(14,2))`, `issued_at (TIMESTAMPTZ NULL)`, `cancelled_at (TIMESTAMPTZ NULL)`, `cancellation_reason (TEXT NULL)`, `manual_tax_override (BOOL)`, `override_reason (TEXT NULL)`, `pdf_storage_key` | `UNIQUE(organization_id, invoice_number)`; `CHECK(balance_due >= 0)`; Issued invoices immutable; Mandatory RLS |
| `invoice_items` | `id (PK)`, `organization_id (FK)`, `invoice_id (FK)`, `description`, `hsn_sac_code`, `quantity (NUMERIC(10,2))`, `unit_price (NUMERIC(14,2))`, `gst_rate (NUMERIC(5,2))`, `line_total (NUMERIC(14,2))` | Index `(invoice_id)`; Mandatory RLS |
| `credit_notes` | `id (PK)`, `organization_id (FK)`, `workspace_id (FK)`, `invoice_id (FK)`, `credit_note_number`, `issue_date`, `reason`, `subtotal_amount (NUMERIC(14,2))`, `cgst_amount (NUMERIC(14,2))`, `sgst_amount (NUMERIC(14,2))`, `igst_amount (NUMERIC(14,2))`, `total_amount (NUMERIC(14,2))`, `pdf_storage_key`, `created_at` | `UNIQUE(organization_id, credit_note_number)`; Immutable once issued; Mandatory RLS |
| `payments` | `id (PK)`, `organization_id (FK)`, `invoice_id (FK)`, `entry_type (ENUM: PAYMENT/REVERSAL/REFUND)`, `parent_payment_id (FK NULL)`, `cash_received (NUMERIC(14,2))`, `tds_deducted (NUMERIC(14,2) DEFAULT 0)`, `total_settled (NUMERIC(14,2))`, `payment_date`, `method (NEFT/RTGS/IMPS/UPI/WIRE/OTHER)`, `reference_number`, `reversal_reason (TEXT NULL)`, `notes`, `created_at` | Source of truth for balances; `PAYMENT` has positive `cash_received >= 0`, `REVERSAL`/`REFUND` offsets prior entry; `DELETE` revoked; Mandatory RLS |
| `payment_reminders` | `id (PK)`, `organization_id (FK)`, `invoice_id (FK)`, `trigger_type (BEFORE_DUE/ON_DUE/AFTER_DUE)`, `offset_days (INT)`, `recipient_scope (CREATOR/FINANCE/AGENCY_DRAFT/AGENCY_AUTO)`, `is_enabled` | Configured per invoice/org |
| `reminder_events` | `id (PK)`, `organization_id (FK)`, `invoice_id (FK)`, `reminder_id (FK NULL)`, `idempotency_key (UNIQUE)`, `channel (IN_APP/EMAIL_DRAFT/EMAIL_SENT)`, `recipient_email`, `subject`, `body_preview`, `status (DRAFTED/SENT/FAILED/CANCELLED)`, `sent_at` | `UNIQUE(idempotency_key)` prevents duplicate sends |
| `financial_audit_events` | `id (PK)`, `organization_id (FK)`, `actor_user_id (FK)`, `entity_type`, `entity_id`, `event_type`, `before_state (JSONB)`, `after_state (JSONB)`, `reason`, `created_at` | Append-only immutable table |

### 6.5 Infrastructure & Telemetry Schema
- `background_jobs` & `job_execution_logs`: Task ID, queue name, correlation ID, status, retry count, error trace, duration ms.
- `notifications` & `notification_deliveries`: In-app notification feed + delivery status.
- `model_usage`: `organization_id`, `task_type`, `provider`, `model_name`, `model_version`, `prompt_version`, `input_tokens`, `output_tokens`, `estimated_cost_usd`, `inference_duration_ms`, `created_at`.
- `system_configuration`: Key-value feature flags, default refresh intervals, global rate limits.

### 6.6 Retention & Archival Rules
- Raw `discovered_content` unreferenced by any `recommendations`, `content_drafts`, or `content_publications` is archived/pruned after **90 days**.
- `content_metrics_snapshots` older than **30 days** are compacted to 1 snapshot/day.
- `audit_logs` and `financial_audit_events` are retained for **7+ years** (matching statutory Indian tax/accounting expectations).

---

## 7. API Architecture (`/api/v1`)

### 7.1 Standards
- **Versioning:** URI prefix `/api/v1/...`. OpenAPI 3.1 auto-generated by FastAPI; exported to `packages/api-contracts/openapi.json` to generate TypeScript types.
- **Pagination:** Cursor-based (`?cursor=...&limit=20`, max 100) for high-volume feeds (`discovery`, `recommendations`, `audit_logs`); offset/page pagination for CRM tables (`brands`, `deals`, `invoices`).
- **Filtering & Sorting:** Explicit allowlisted query parameters (`?status=...&stage=...&window_hours=144&sort=-published_at`).
- **Error Envelope:** RFC 7807-inspired JSON (`error_code`, `message`, `details`, `correlation_id`).
- **Idempotency:** Required `Idempotency-Key` header on payment recording, invoice issuance, and external reminder dispatch endpoints.
- **Rate Limiting:** Redis token-bucket / sliding-window headers (`X-RateLimit-Limit`, `X-RateLimit-Remaining`, `Retry-After`) per IP and per `organization_id`.

### 7.2 Route Groups

| Prefix | Responsibilities | Primary Auth/Permissions |
|---|---|---|
| `/api/v1/auth` | Register, login, refresh, logout, password reset, email verify, `/me` | Public (login/reg) / Authenticated |
| `/api/v1/organizations` | Create/update org, workspaces, switch active workspace, invites, role updates | `org_owner`, `org_admin` |
| `/api/v1/users` | Profile, preferences, active sessions | Authenticated user |
| `/api/v1/creators` | Creator profile CRUD, onboarding submission & step autosave | `creator`, `manager`, `org_admin` |
| `/api/v1/personas` | Active persona, manual edit, locked fields, AI refinement preview, version history, rollback | `creator`, `manager`, `org_admin` |
| `/api/v1/integrations` | OAuth start/callback (Instagram, YouTube), token health, disconnect, manual CSV/JSON analytics import | `creator`, `org_admin` |
| `/api/v1/discovery` | Discovered items feed (filtered by freshness window 6h–6d), manual external URL import, watchlist management | `creator`, `manager` |
| `/api/v1/trends` | Emerging topic clusters, cross-platform momentum, topic detail & evidence snapshots | `creator`, `manager` |
| `/api/v1/recommendations` | Daily Top ≤10 feed, snapshot metadata (`generated_at`), manual refresh (rate-limited), save/dismiss/alt-angle actions | `creator`, `manager` |
| `/api/v1/content` | Drafts CRUD, AI outline/script/hook/CTA generation (SSE/async job), content calendar events | `creator`, `manager` |
| `/api/v1/publications` | Publish tracking, link draft/rec to external post, manual/API metrics import | `creator`, `manager` |
| `/api/v1/analytics` | Content performance normalized vs baseline, continuous learning insights | `creator`, `manager`, `viewer` |
| `/api/v1/brands` | Brand CRM CRUD, brand revenue summary | `manager`, `finance_manager`, `org_admin` |
| `/api/v1/agencies` | Agency directory CRUD, agency payment behavior metrics | `manager`, `finance_manager`, `org_admin` |
| `/api/v1/deals` | Sponsorship deals CRUD, stage transitions, deliverables CRUD, contract attachment upload | `manager`, `finance_manager`, `creator` |
| `/api/v1/invoices` | Invoice CRUD (draft only), GST calculation preview, issue (locks immutability), cancel/void, credit notes, PDF download, manual tax override | `finance_manager`, `org_admin` |
| `/api/v1/payments` | Record payment (cash + TDS), record payment reversal/refund, payment history, ledger balance reconciliation | `finance_manager`, `org_admin` |
| `/api/v1/reminders` | Reminder schedule config, draft preview, approve & send (opt-in), reminder history | `finance_manager`, `org_admin` |
| `/api/v1/reports` | Revenue reports (monthly/quarterly/yearly), aging buckets, contracted vs invoiced vs collected vs forecast | `finance_manager`, `org_owner`, `org_admin` |
| `/api/v1/notifications` | In-app notifications list, mark read, channel preferences | Authenticated |
| `/api/v1/settings` | Org/workspace settings, GST profile, verified email sender setup, data export | `org_owner`, `org_admin` |
| `/api/v1/admin` | Connector health, Celery queue depth, AI cost/usage per tenant, scoring version approval, system logs | `platform_admin` ONLY (hidden/denied otherwise) |

---

## 8. AI & Multi-Agent Architecture

### 8.1 AI Model Gateway (`shared_ai/gateway`) — Local Ollama-First Policy
- Wraps a provider-agnostic gateway (`LiteLLM` / native `Ollama` adapter) behind `generate_structured(task_type, prompt_version, input_payload, response_schema, tenant_id)` and `embed_texts(texts, tenant_id)`.
- **Global Provider & Financial Policy:**
  1. **Ollama Default:** Locally hosted **Ollama** runtime using free/open-source Ollama-compatible models is the default inference and embedding provider (`OLLAMA_BASE_URL` configured separately for local dev vs VPS production—never assuming developer-local Ollama is accessible to production).
  2. **Cloud Providers Disabled by Default:** OpenAI, Anthropic, Gemini, and all paid cloud APIs are **disabled (`CLOUD_AI_ENABLED=false`)** unless explicitly authorized by the project owner. Zero paid AI API keys or subscriptions are required for development or default operation.
  3. **No Silent Cloud Fallback & Graceful Degradation:** If Ollama is unavailable or a model is missing, the gateway **never** falls back to paid cloud inference; it cleanly marks AI capabilities unavailable and surfaces clear degraded-state errors while non-AI features continue operating.
  4. **Data Privacy Boundary:** Private creator personas, unpublished scripts, client records, and financial records are **never** sent to external AI providers without explicit authorization.
  5. **Six Separate Task Model Configurations:** Configurable routing, timeouts, retries, capability checks (`/api/tags`), and structured Pydantic output validation across:
     - `general_reasoning`
     - `fast_classification`
     - `content_analysis`
     - `content_generation`
     - `embeddings` (local vector generation for `pgvector`)
     - `validation_evaluation`
  6. **Observability & Benchmarking:** Records `model_name`, `model_version`, `prompt_version`, `inference_duration_ms`, and token/usage estimates where available. Before introducing or deploying any model (especially on Hostinger KVM 4), benchmark memory, latency, output quality, disk footprint, and hardware compatibility—and obtain owner approval before downloading large models or modifying existing Ollama setups.
  7. **Prompt Versioning & Request Guard:** Versioned prompt templates (`prompts/<agent>/v1.yaml`), Pydantic schema validation + 1-time JSON repair retry, and per-tenant inference rate/token ceilings in Redis.

### 8.2 The 4-Stage Intelligence Funnel (Mandatory 1,000 → 100 → All 100 Validated → Top ≤10)

```text
Stage 1: Ingestion & Normalization (Deterministic Code — $0 LLM cost)
  1,000+ discovered candidates -> URL/hash dedup -> intra-platform percentile normalization -> freshness gate (<=144h)
        ↓
Stage 2: Trend Analysis & Eligibility Filter (Embeddings + Clustering — Near-$0 cost)
  Embed titles/summaries -> pgvector similarity vs active PersonaVersion -> topic clustering -> hard topic exclusions
        ↓
Stage 3: Decision Engine — Jev/Jeff Adapter (Configurable Hybrid Ranker)
  Inputs: 7 weighted factors (Persona 25%, Velocity 20%, Freshness 15%, Audience 15%, Cross-Platform 10%, Differentiation 10%, Feasibility 5%)
          + Creator-specific learned affinity adjustments (when human-approved baseline data exists)
  Model: Pluggable `DecisionModelAdapter` (baseline weighted scorer + lightweight LLM tie-breaker, ready for Jev/Jeff)
  Outputs: Shortlist of 100 candidates (exact target 100 when eligible pool >= 100)
        ↓
Stage 4: Independent Validator Sub-Agent (Evaluates ALL 100 Shortlisted Candidates)
  Evaluates ALL 100 candidates independently (no access to Decision Engine internal reasoning)
  Scores EVERY candidate 0–10 across 10 rubric dimensions
  Strict qualification gate: score > 5.0 AND approved == true
  Ranks qualifying candidates -> Returns best 10 for RecommendationSnapshot
  (If fewer than 10 score > 5.0, returns fewer than 10 + explicit shortfall_reason)
```

#### Economical 100-Candidate Validation Strategy
Evaluating all 100 shortlisted candidates independently must remain affordable on every 1–2h refresh cycle:
1. **Structured Micro-Batching (10 × 10):** Group the 100 candidates into **10 micro-batches of 10 candidates each** (compact normalized payloads: `candidate_id`, `title`, `summary <= 300 chars`, `platform`, `velocity_percentile`, `cluster_label`, `metric_completeness`, plus shared `PersonaVersion` summary). This eliminates 90% of redundant system-prompt + persona token overhead compared to 100 separate calls, while enforcing a strict array schema returning 10 distinct `ValidationResult` items.
2. **100% Coverage & Fallback Retry:** Backend code verifies every `candidate_id` in the 100-item shortlist received a valid score (`0.0–10.0`). Any omitted ID automatically triggers a single-item fallback validation retry so **all 100 candidates** always have a persisted `validation_results` row.
3. **Fast-Tier Model Routing + Cross-Cycle Reuse:** Route the 100-candidate Validator pass to the configured `validation_evaluation` local Ollama model profile. If an identical `(discovered_content_id, persona_version_id)` was validated within the current freshness cycle without material metric velocity change, reuse its prior evaluation record in the new `decision_run` to conserve local compute.

### 8.3 Agent Specifications

1. **Trend Analysis Agent (`intelligence/trends`)**
   - Deterministic core: computes engagement velocity $\frac{\Delta \text{engagement}}{\Delta t}$, intra-platform z-score/percentile, saturation index (cluster density in last 72h), and cross-platform signal count.
   - AI assist (optional/batched): labels emergent topic clusters with concise human-readable cluster titles.
2. **Decision Engine — Jev/Jeff (`intelligence/decision`)**
   - Abstract `DecisionModelAdapter` protocol with `rank_candidates(persona, candidates, scoring_version, limit=100) -> list[RankedCandidate]`.
   - **Unresolved Identity Handling:** Until the project owner confirms what model/API "Jev/Jeff" refers to, `BaselineHybridDecisionAdapter` runs deterministic weighted scoring + optional LiteLLM rerank to select the 100-candidate shortlist. Switching to Jev/Jeff requires only adding a new adapter class and configuration key.
3. **Validator Sub-Agent (`intelligence/validator`)**
   - Runs as a separate LangGraph node / Celery step evaluating **all 100** Decision Engine shortlist candidates via economical micro-batching.
   - Rubric: Persona alignment, Audience usefulness, Evidence reliability, Trend freshness, Originality opportunity, Production feasibility, Topic saturation, Brand safety, Misinformation risk, Content relevance.
   - Output schema matches Section 14 (`candidate_id`, `score` 0–10, `approved`, `confidence`, `reasons`, `risks`, `recommended_angle`). Only `score > 5.0` enters the eligible pool, from which the top 10 are ranked and returned.
4. **Content Workspace Assistant (`intelligence/workspace`)**
   - Generates original hooks, outlines, scripts, and CTAs strictly grounded in the creator's active `PersonaVersion` (language, humor, technical depth, storytelling style) and cited source facts—explicitly instructed never to paraphrase or copy source transcripts verbatim.
5. **Continuous Learning Feedback Engine (`intelligence/learning`)**
   - Captures and learns from **creator-specific multidimensional signals**:
     - **Creative Dimensions:** `hook_structure_tag`, `storytelling_format`, `language`, `duration_seconds` / duration bucket, `topic_category`.
     - **Quality & Depth Metrics:** `avg_retention_pct`, `shares`, `saves`, `share_rate`, `save_rate`, `engagement_per_follower` (relative to creator audience size), and rolling **historical performance** by platform/format/age cohort (`T+24h`, `T+72h`, `T+7d`, `T+30d`).
   - Computes `normalized_performance_ratio = actual_metric / expected_baseline(account_size, video_age, platform, format, duration_bucket)` and updates `creator_learning_affinities`.
   - **Creator-Specific Personalization:** Feeds learned creator affinities (e.g., which hook structures, storytelling formats, languages, and durations consistently yield higher retention and saves for *this specific creator*) into the Decision Engine and Workspace suggestions so recommendations evolve from generic global trends into creator-specific intelligence.
   - **Human-Approved Governance:** Proposed scoring weight or persona-baseline changes require sufficient labeled sample volume and explicit human review/approval (comparing new vs previous `ScoringVersion` on historical backtests) before activation.

---

## 9. Integration Eligibility & Quota Policy

See [docs/integrations/feasibility.md](file:///c:/Users/mcsr8/Desktop/contentos/docs/integrations/feasibility.md) for the full matrix:
- **YouTube Data API v3:** Operates within the **10,000 units/day** default quota using a shared watchlist-first allocation (~5,000 units `playlistItems.list` + batched `videos.list` at 1 unit/call; <=3,000 units capped `search.list` at 100 units/call; ~2,000 units creator OAuth sync/reserve).
- **Reddit Data API:** Enabled strictly for internal/permitted evaluation until **Reddit commercial API licensing** is verified and approved for multi-tenant SaaS use.
- **X & TikTok:** Paid/restricted automated discovery integrations are **deferred**; **no unauthorized scraping** is permitted.
- **Manual Imports:** First-class **Manual URL Import** (for discovery references) and **Manual CSV/JSON Analytics Import** (for Instagram/YouTube/other metrics) are preserved across onboarding, discovery, and analytics.

---

## 10. Revenue OS — Financial Ledger & GST Specification

### 10.1 Payment Ledger & Invoice Immutability (`revenue/ledger`)
- **Single Source of Truth:** Invoice balances are never edited manually. Every transaction runs inside a row-locked (`SELECT ... FOR UPDATE` on `invoices`) DB transaction that recomputes:
  - `cash_received_total = SUM(payments.cash_received)` (net of `REVERSAL`/`REFUND` negative offsets)
  - `tds_deducted_total = SUM(payments.tds_deducted)` (net of reversals)
  - `credit_notes_applied = SUM(credit_notes.total_amount)`
  - `balance_due = total_amount - credit_notes_applied - cash_received_total - tds_deducted_total`
- **Partial Payments & Reversals:** Multiple partial payments accumulate cleanly (`ISSUED` -> `PARTIALLY_PAID` -> `PAID`). A bounced cheque / bank reversal / refund creates an explicit `REVERSAL` or `REFUND` ledger row referencing `parent_payment_id` and automatically re-opens `balance_due` and reverts invoice status (`PAID` -> `PARTIALLY_PAID`/`ISSUED`/`OVERDUE`).
- **TDS Separation:** `cash_received` (actual bank inflow) and `tds_deducted` (tax withheld by client) are tracked in separate columns so cash-flow reports reflect real cash collected while invoice settlement credits full gross value (`cash_received + tds_deducted`).
- **Credit Notes & Invoice Cancellation:** Pre-issue `DRAFT` invoices can be edited or discarded. Once `ISSUED`, invoice line items and totals are immutable: cancelling before collection uses an audited `CANCELLED` status transition with reason; post-issue adjustments/returns require issuing an immutable `credit_notes` record (`CN-...`). `DELETE` privileges on `invoices`, `credit_notes`, `payments`, and `financial_audit_events` are revoked from `contentos_app`.

### 10.2 Indian GST Calculation Engine (`revenue/gst`)
All math uses `decimal.Decimal` rounded to 2 decimal places with `ROUND_HALF_UP`:
- **Creator GST Status:**
  - `creator_is_gst_registered == False`: `tax_type = NONE`, `cgst = sgst = igst = 0.00`, `total = subtotal`.
  - `creator_is_gst_registered == True`:
    - Same state code (`creator.state_code == client.state_code`): `tax_type = CGST_SGST` (`cgst_rate = gst_rate / 2`, `sgst_rate = gst_rate / 2`).
    - Different state code (or interstate supply): `tax_type = IGST` (`igst_rate = gst_rate`).
    - Export of services (foreign brand, USD/EUR, LUT): `0%` IGST option supported via explicit tax treatment selection.
- **Pricing Modes:**
  - *Exclusive:* `tax = subtotal * rate / 100`; `total = subtotal + tax`.
  - *Inclusive:* `subtotal = total / (1 + rate / 100)`; `tax = total - subtotal`.
- **Overrides:** Manual tax edits set `manual_tax_override = True`, require `override_reason`, and write a `financial_audit_events` record. *Legal disclaimer: Tax rules must be reviewed by a Chartered Accountant prior to production billing.*

### 10.3 Revenue Separation & Forecasting
Dashboard & Reports **never** sum these together:
1. **Contracted Revenue:** Sum of `deal_value` for deals in `Confirmed` through `Paid` stages.
2. **Invoiced Revenue:** Sum of `total_amount` (and pre-tax `subtotal_amount` view) on `ISSUED`/`PARTIALLY_PAID`/`PAID`/`OVERDUE` invoices (net of issued `credit_notes`).
3. **Collected Revenue:** Sum of `payments.cash_received` (net of reversals/refunds; `tds_deducted` shown separately as tax-withheld credit).
4. **Outstanding Receivables:** Sum of `invoices.balance_due` (derived from `total_amount - credit_notes_applied - cash_received_total - tds_deducted_total`) for unpaid/overdue invoices.
5. **Forecasted Revenue:** Transparent historical weighted sum: $\sum (\text{deal\_value} \times \text{stage\_probability}) + \text{historical\_baseline\_band}$, with explicit confidence range and sample size shown.

---

## 11. Background Job Architecture (Celery + Redis)

### 11.1 Dedicated Queues
1. `ingestion`: Connector polling, normalization, deduplication.
2. `analysis`: Embeddings generation, clustering, trend velocity calculations.
3. `ai_eval`: Decision Engine + Validator Sub-Agent + Workspace script generation.
4. `analytics`: Creator OAuth metric sync (YouTube/Instagram) + performance normalization.
5. `notifications`: In-app alerts, digests.
6. `finance_reminders`: Daily overdue invoice status checks + idempotent reminder generation.

### 11.2 Reliability Controls
- **Distributed Locks:** Redis lock (`lock:task:<scope>`) prevents concurrent runs of the same connector or creator refresh.
- **Retry Policy:** Exponential backoff with jitter (`max_retries=5`) on transient `429`/`5xx` HTTP errors; immediate dead-letter routing (`dlq` queue / `background_jobs.status = FAILED_DLQ`) on schema/auth failures.
- **Idempotency:** Recommendation generation checks if meaningful new data arrived since last snapshot (`new_items_count >= threshold` or `age > max_ttl`) before burning LLM tokens.

---

## 12. Infrastructure, Resource Budget & Deployment

- **Development (`docker-compose.yml`):** Hot-reload Next.js + FastAPI + Postgres/pgvector + Redis + single Celery worker + Beat.
- **Production (`docker-compose.prod.yml`):** Multi-stage slim builds, Caddy HTTPS reverse proxy, resource limits (`cpus`, `mem_limit`) defined in [docs/deployment/vps-capacity.md](file:///c:/Users/mcsr8/Desktop/contentos/docs/deployment/vps-capacity.md), container healthchecks, rotating JSON logs, encrypted daily `pg_dump` to off-VPS S3 storage.
- **Pre-Deployment Gate:** Verify exact Hostinger KVM 4 vCPU, RAM, disk, swap, OS, and backup status, and benchmark candidate quantized Ollama models (RAM, latency, output quality, disk) with owner approval before downloading models or finalizing container memory allocations.

---

## 13. Observability & Testing Strategy

### 13.1 Observability Stack
- **Structured Logging:** `structlog` JSON output in API & Celery workers with `correlation_id`, `organization_id`, `user_id`, `task_id`.
- **Metrics:** `/metrics` Prometheus endpoint exposing FastAPI latency/errors, Celery queue depths, connector success/rate-limit counters, LLM tokens/cost per tenant, validation pass rate, and snapshot freshness.
- **Alerting:** Lightweight alert rules for DB disk >80%, Redis down, DLQ growth >0, connector auth expiry, and daily AI budget >85%.

### 13.2 Testing Pyramid & Acceptance Criteria
- **Unit (`pytest` / `vitest`):** Decimal GST calculations, payment due date math, RBAC permission matrix, trend velocity & intra-platform percentile math, Validator >5.0 threshold gate. (Target: >90% coverage on `revenue/gst` and `core/auth`).
- **Integration (`pytest` + real Postgres+pgvector testcontainer):** Multi-tenant **mandatory RLS (`FORCE ROW LEVEL SECURITY`)** isolation, **connection-pooling isolation tests** (`QueuePool` `pool_size=2, max_overflow=0` interleaving Tenants A & B + verifying unset `app.current_org_id` returns 0 rows), Celery worker `TenantContext` binding, OAuth state/PKCE validation, Alembic up/down migrations, Celery idempotency & retry behavior, and transactional payment/reversal/credit-note balance reconciliation.
- **Security Suite:** Automated cross-tenant IDOR matrix testing every `/api/v1/*` route across all roles; verification that `contentos_app` cannot `BYPASSRLS` or `DELETE` financial ledger rows; SSRF private-IP block test; malicious SVG/script upload rejection; prompt injection regression cases.
- **AI Evaluation Harness:** Golden dataset of 50+ creator-topic pairs measuring persona alignment, zero fabricated citations, duplicate suppression rate, and Validator precision/recall before promoting any prompt or `ScoringVersion`.
- **E2E (`Playwright`):** Full journeys — Signup → Onboarding → Persona → Top 10 → Script Draft → Deal → GST Invoice → Payment → Revenue Report.

---

## 14. Risk Register

| ID | Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|---|
| R1 | Jev/Jeff model identity unresolved | Medium | High | `DecisionModelAdapter` abstraction + baseline hybrid ranker |
| R2 | X / TikTok / Reddit commercial API cost or restriction | High | High | Defer X/TikTok; gate Reddit commercial SaaS on verified licensing; preserve Manual URL/Analytics Imports |
| R3 | Meta App Review delays Instagram OAuth | Medium | High | Early submission + full CSV/JSON Manual Analytics Import fallback |
| R4 | YouTube 10k/day quota exhaustion | High | Medium | Watchlist `playlistItems` (1 unit) over `search.list` (100 units) + shared niche caching |
| R5 | VPS OOM under Ollama + Celery + Postgres + Next.js | High | Medium | Verify KVM 4 RAM first, benchmark quantized Ollama models before download, serialize `worker-ai` concurrency |
| R6 | Cross-tenant data leak / pool bleed | Critical | Low | `TenantContext` + mandatory `FORCE ROW LEVEL SECURITY` (`NOBYPASSRLS`) + CI IDOR & pooling tests |
| R7 | GST legal edge cases | High | Medium | Configurable tax rules, immutable ledger/credit notes, audited overrides, mandatory CA legal review pre-launch |
| R8 | Inference saturation / unauthorized paid cloud usage | High | Medium | 1,000→100→all-100 micro-batched validation, snapshot TTL caching, cloud disabled by default (`CLOUD_AI_ENABLED=false`) |

---

## 15. Unresolved Decisions (Require Owner Confirmation)

1. **Jev / Jeff Model Identity:** Confirm whether Jev/Jeff is an internal codename, a specific proprietary/open model, or a fine-tuned model endpoint.
2. **Hostinger KVM 4 Live Verification:** Provide/run hardware verification output (`lscpu`, `free -h`, `df -h`) once VPS is provisioned.
3. **Reddit Commercial Licensing & Paid X/Trends Budget:** Confirm whether MVP launches strictly on free/Tier-1 APIs (YouTube, HN, Product Hunt, RSS, Connected IG + Manual Import) or if paid X/Trends/Reddit commercial tiers are budgeted.
4. **Primary Billing Gateway (Phase 12):** Confirm Razorpay (India-first INR/GST) vs Stripe (global USD) or dual support.
5. **Email Sender Provider (Revenue Reminders):** Confirm SMTP/API provider (e.g., Resend, AWS SES, Postmark) and whether Nightclub's domain will send on creators' behalf or per-org custom SMTP/DKIM.
6. **CA Review of GST Rules:** Confirm whether Nightclub initially acts as agency-of-record or if each independent creator issues invoices under their own GSTIN/non-GST status.
