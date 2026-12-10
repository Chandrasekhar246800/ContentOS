# ContentOS — Incremental Delivery Roadmap (Phases 0–13)

**Rule:** Every phase concludes with automated test verification, a completion report, and an explicit owner approval checkpoint before advancing.

---

## Phase 0 — Architecture & Feasibility *(Approved & Complete)*
- **Objectives:** Complete system design, integration feasibility verification, database schema, API contracts, security threat model, VPS sizing model, and raw UI blueprint (`design.md`).
- **Deliverables:** `ContentOS_Architecture.html`, `implementation.md`, `design.md`, `README.md`, `docs/architecture/decisions.md`, `docs/integrations/feasibility.md`, `docs/security/threat-model.md`, `docs/phases/roadmap.md`, `docs/deployment/vps-capacity.md`.
- **Checkpoint:** **STOP for explicit project owner approval.**

## Phase 1 — Project Foundation *(Implemented & Verified)*
- **Objectives:** Initialize monorepo (`apps/web`, `apps/api`, `services/workers`, `services/scheduler`, `packages/api-contracts`), Docker Compose dev environment (Postgres+pgvector, Redis), Alembic migrations baseline, structured logging with correlation IDs, `/healthz` & `/readyz` endpoints, CI lint/typecheck/test workflow.
- **Acceptance Criteria:** `docker compose up` boots all services cleanly; Alembic applies/reverts cleanly; CI passes lint, typecheck, and smoke tests.

## Phase 2 — Authentication & Multi-Tenancy *(Implemented & Verified — Current Completed Baseline)*
- **Objectives:** User registration/login (Argon2id, HttpOnly refresh + JWT), Organizations, Workspaces, split `organization_memberships` & `workspace_memberships`, RBAC permission matrix, mandatory PostgreSQL RLS (`ENABLE` + `FORCE ROW LEVEL SECURITY`, `NOBYPASSRLS` role `contentos_app`), connection-pooling isolation tests, AuditLog emission, Account & Team settings UI.
- **Acceptance Criteria:** Cross-tenant IDOR & connection-pooling isolation test suites pass 100%; unset `app.current_org_id` returns 0 rows; Finance routes blocked for `viewer` and `creator` (unless granted); password reset & session revocation verified.

## Phase 3 — Creator Onboarding & Persona Engine *(Pending Owner Approval)*
- **Objectives:** Multi-step structured onboarding wizard (all 8 categories), `CreatorProfile`, `CreatorPersona`, immutable `PersonaVersion` history, manual override protection (AI never overwrites user-locked fields), local Ollama embedding generation (with graceful degradation if Ollama is offline).
- **Acceptance Criteria:** Onboarding completion generates a valid versioned `CreatorPersona` + local vector embedding (or records pending embedding when Ollama is offline); editing creates a new version without data loss; rollback to prior version works.

## Phase 4 — Content Discovery & Authorized Integrations
- **Objectives:** `ContentSourceAdapter` interface + capability registry, Tier 1 connectors within documented eligibility (YouTube Data API v3 10k units/day watchlist-first budget, Hacker News, Product Hunt, RSS/Tech News; Reddit gated until commercial licensing verified; X & TikTok deferred), Instagram Graph API OAuth + Manual URL & CSV/JSON Analytics Import fallbacks, Celery `ingestion` queue, Redis quota guards, URL/content hash deduplication.
- **Acceptance Criteria:** Scheduled ingestion runs every 30–60 min without exceeding API quotas (YouTube <= 10k units/day); duplicate URLs/canonical IDs merge cleanly; missing metrics remain `NULL` (never fabricated); zero unauthorized scraping.

## Phase 5 — Six-Day Trend Intelligence & Scoring
- **Objectives:** Configurable freshness windows (6h, 12h, 24h, 3d, 6d default = 144h), intra-platform metric normalization, engagement velocity computation, embedding-based topic clustering (`pgvector`), persona-to-content relevance scoring.
- **Acceptance Criteria:** Older content (>144h) excluded from newly trending pool; deterministic scoring matches unit test golden fixtures; topic clusters group related cross-platform items.

## Phase 6 — AI Gateway, Decision Engine (Jev/Jeff Adapter) & Validator
- **Objectives:** Local Ollama-first `AIModelGateway` (cloud providers disabled by default, no silent cloud fallback, 6 separate task model configs, capability checks, timeouts/retries, prompt versioning, Pydantic structured output, observability, graceful degradation); `DecisionModelAdapter` selecting 100 candidates from 1,000; independent Validator sub-agent evaluating **all 100** candidates economically via micro-batching (0–10 scoring, strictly `> 5.0` gate, ranking best 10 or fewer with shortfall explanation); offline evaluation dataset harness & model benchmark suite.
- **Acceptance Criteria:** Funnel narrows 1,000 -> 100 (Decision Engine) -> all 100 receive persisted `validation_results` -> Top <=10 without fabricating entries when <10 qualify; all 6 task model profiles route cleanly to Ollama without paid cloud keys; unavailable Ollama degrades gracefully without cloud fallback; prompt injection test suite passes.

## Phase 7 — Daily Top 10 Recommendations Dashboard
- **Objectives:** Main Creator Dashboard, Recommendation Feed, Topic Detail Drawer/Page, snapshot caching (1–2h refresh cadence + manual refresh rate limit), Save/Dismiss/Plan/Alternative-Angle actions, last-refreshed indicator.
- **Acceptance Criteria:** Dashboard renders Top <=10 with complete evidence attribution and confidence level; actions persist and emit feedback events; graceful empty/degraded states if fewer than 10 qualify.

## Phase 8 — Content Creation Workspace
- **Objectives:** Topic research view with cited source references, hook/outline/script drafting adapted to creator language & storytelling style (e.g., Telugu tech storytelling), CTA suggestions, anti-plagiarism guardrails, Content Calendar, Publication tracking.
- **Acceptance Criteria:** Generated drafts reflect active `PersonaVersion` language/tone; drafts link back to source evidence and recommendation IDs; calendar drag/reschedule updates statuses cleanly.

## Phase 9 — Continuous Learning & Performance Feedback Loop
- **Objectives:** Import published content metrics (YouTube/Instagram OAuth + manual entry), learn from hook structures, storytelling formats, language, video duration, topic categories, retention, shares, saves, audience-normalized engagement, and historical baselines; update `creator_learning_affinities` so recommendations become creator-specific rather than generic global trends; statistical weight review proposals (human-approved before activating new `ScoringVersion`).
- **Acceptance Criteria:** Normalization accurately distinguishes high-retention/high-save content relative to creator audience size from raw view totals; creator-specific affinities influence ranking; proposed scoring weight changes require explicit human approval and A/B backtest comparison.

## Phase 10 — Revenue OS (CRM, Deals, GST Invoices, Ledger, Reminders)
- **Objectives:** Brand & Agency directories, Contacts, flexible Sponsorship Deal pipeline & Deliverables, Indian GST calculator (`Decimal` precision: CGST/SGST/IGST, inclusive/exclusive, GST vs non-GST, audited overrides, subject to CA review), immutable issued Invoices + Credit Notes + audited Cancellations, source-of-truth Payment Ledger (separating cash received vs TDS deducted, partial payments, and reversals/refunds), idempotent Reminder drafts & opt-in external email sending.
- **Acceptance Criteria:** All GST math unit tests pass to 2 decimal places (`ROUND_HALF_UP`); payment/reversal/credit-note reconciliation tests prove ledger is single source of truth; `DELETE` revoked on financial ledger tables; duplicate reminder guard prevents double-sending.

## Phase 11 — Revenue Analytics & Forecasting
- **Objectives:** Revenue Dashboard strictly separating Contracted, Invoiced, Collected, Outstanding, and Forecasted revenue; monthly/quarterly/yearly breakdowns; Brand & Agency payment-aging reports; transparent historical weighted-pipeline forecasting with confidence bands.
- **Acceptance Criteria:** Financial reconciliation tests prove zero discrepancy between ledger rows and dashboard totals; late-paying agencies surface accurately in aging report.

## Phase 12 — SaaS Commercialization
- **Objectives:** Subscription plans & `Entitlement` enforcement across modules/quotas, usage metering dashboard, billing provider adapter (Stripe/Razorpay webhook handling), Platform Admin tenant management & AI cost overview.
- **Acceptance Criteria:** Quota enforcement cleanly blocks/prompts upgrade when plan limits are reached; webhook idempotency verified against replay attacks.

## Phase 13 — Production Hardening & VPS Deployment
- **Objectives:** Live VPS hardware verification (`vps-capacity.md`), production Ollama model benchmarking (RAM, latency, quality, disk) with explicit owner approval before downloading models, production Docker Compose (`Caddy/Nginx` HTTPS, resource limits, log rotation), automated encrypted backups + verified restore drill, load testing, security audit, alerting setup, runbooks.
- **Acceptance Criteria:** Backup restore tested onto clean instance; HTTPS A+ / security headers verified; 72-hour soak test on staging/prod passes with zero OOM kills or unhandled queue failures.

---

## MVP Recommendation (Fastest Path to Nightclub Internal Value)
To deliver immediate value to Nightclub's internal creators without overbuilding unvalidated features:
- **MVP Bundle A (Core + Intelligence MVP):** Phases 1–7 (with Tier 1 Discovery: YouTube 10k-quota watchlist + HN + Product Hunt + RSS + Connected Instagram / Manual URL & CSV Import; Reddit enabled for SaaS only once commercial licensing verified; baseline Decision Adapter selecting 100 + Validator evaluating all 100 -> Daily Top <=10 + basic Script Outline).
- **MVP Bundle B (Revenue MVP):** Phase 10 + core Phase 11 metrics (Deals, GST Invoices, Payment Tracking, Reminder Drafts, Monthly Revenue Summary).
- **Defer to Post-MVP:** Live Stripe/Razorpay billing (Phase 12), paid X/TikTok/Trends API tiers, automated ML weight auto-tuning (Phase 9 keeps human-reviewed statistical insights first), and full-scale external email auto-dunning (keep human-approved drafts first).
