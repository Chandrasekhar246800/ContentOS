# ContentOS — Consolidated Incremental Delivery Roadmap (Phases 0–7)

**Rule:** Every phase concludes with automated test verification, a completion report, and an explicit owner approval checkpoint before advancing.

---

## Roadmap Structure (Consolidated 8-Phase Plan)

| Consolidated Phase | Original Mapping | Status |
|---|---|---|
| **Phase 0 — Architecture, Foundation & Security** | Original Phases 0, 1, 2 | **Completed & Verified (`b4470f49f2da88102460a45270b87dc4b8574079`)** |
| **Phase 1 — Creator Onboarding & Persona Engine** | Original Phase 3 | **Completed & Verified *(Pending Owner Approval for Phase 2)*** |
| **Phase 2 — Content Discovery & Trend Intelligence** | Original Phases 4, 5 | Pending Owner Approval |
| **Phase 3 — AI Intelligence & Recommendation Engine** | Original Phases 6, 7 | Pending Owner Approval |
| **Phase 4 — Content Creation & Performance Learning** | Original Phases 8, 9 | Pending Owner Approval |
| **Phase 5 — Revenue OS & Revenue Analytics** | Original Phases 10, 11 | Pending Owner Approval |
| **Phase 6 — SaaS Commercialization** | Original Phase 12 | Pending Owner Approval |
| **Phase 7 — Local Validation, Production Hardening & Deployment** | Original Phase 13 | Pending Owner Approval |

---

## Phase 0 — Architecture, Foundation & Security *(Completed — Commit `b4470f49f2da88102460a45270b87dc4b8574079`)*
- **Original Scope Consolidated:** Phase 0 (Architecture & Feasibility), Phase 1 (Monorepo, Docker Compose, Postgres+pgvector, Redis/Celery, Alembic, CI), and Phase 2 (Argon2id Auth, HttpOnly Refresh Rotation, Organizations, Workspaces, Split Memberships, 7-Role RBAC, Mandatory `FORCE ROW LEVEL SECURITY`, Pool Isolation, Append-Only `audit_logs`).
- **Artifacts:** `implementation.md`, `design.md`, `decisions.md`, `threat-model.md`, `phase-1-technical-design.md`, `phase-1-completion-report.md`, `phase-2-technical-design.md`, `phase-2-completion-report.md` (with 10-point closeout audit).

## Phase 1 — Creator Onboarding & Persona Engine *(Completed — Pending Phase 2 Approval)*
- **Objectives:** Multi-step 9-screen onboarding wizard covering all 8 required persona categories (`Welcome`, `Creator Information`, `Niche Selection`, `Audience Definition`, `Content Preferences`, `Platform Connection` with functional manual CSV/JSON import fallback, `Goals`, `Persona Review`, `Completion`), persistent server-side onboarding state + autosave + idempotent completion, `CreatorProfile`, `CreatorPersona`, immutable `PersonaVersion` history, field-level manual override locking, centralized Ollama-first `AIModelGateway` (`CLOUD_AI_ENABLED=false`, graceful deterministic fallback when Ollama or embedding models are unavailable), local `pgvector` embeddings, and `/app/persona/*` editor/history/compare/rollback UI.
- **Acceptance Criteria:** All 8 onboarding categories and 9 screens persist cleanly; onboarding completion generates `PersonaVersion v1` idempotently; manual edits & rollbacks create immutable versions; AI never overwrites locked fields; tenant isolation (`FORCE RLS` + RBAC) verified on all new tables; mocked + live Ollama, Vitest, Playwright E2E, and CI gates pass.

## Phase 2 — Content Discovery & Trend Intelligence *(Original Phases 4–5)*
- **Objectives:** `ContentSourceAdapter` plugin architecture, Tier 1 connectors within documented eligibility (YouTube Data API v3 10k units/day watchlist-first budget, Hacker News, Product Hunt, RSS/Tech News; Reddit gated until commercial licensing verified; X & TikTok deferred), Instagram Graph API OAuth + Manual URL & CSV/JSON Analytics Import fallbacks, Celery `ingestion` & `analysis` queues, URL/hash deduplication, configurable freshness windows (`6h`, `12h`, `24h`, `3d`, `6d` default = `144h`), intra-platform percentile normalization, engagement velocity, `pgvector` topic clustering, persona-to-content relevance scoring.
- **Acceptance Criteria:** Scheduled ingestion operates cleanly within quota budgets; older content (>144h) excluded from newly trending pool; missing metrics remain `NULL` (never fabricated); zero unauthorized scraping.

## Phase 3 — AI Intelligence & Recommendation Engine *(Original Phases 6–7)*
- **Objectives:** Full multi-stage funnel: Decision Engine (`DecisionModelAdapter` / Jev-Jeff adapter) selecting 100 candidates from 1,000 -> independent Validator sub-agent evaluating **all 100** candidates economically via structured micro-batching (0–10 scoring, strictly `> 5.0` gate) -> Daily Top ≤10 Recommendation Dashboard (honest `<10` return with `shortfall_reason`), 1–2h snapshot caching, rate-limited manual refresh, Save/Dismiss/Plan/Alternative-Angle actions.
- **Acceptance Criteria:** 1,000 → 100 → all 100 evaluated → Top ≤10 without fabricating entries; prompt injection suite passes; unavailable Ollama degrades gracefully without cloud fallback.

## Phase 4 — Content Creation & Performance Learning *(Original Phases 8–9)*
- **Objectives:** Content Workspace (research notes, source citations, hooks, outlines, original scripts adapted to creator language & storytelling format, CTAs, Content Calendar, Publication tracking, anti-plagiarism guardrails) + Continuous Learning feedback engine normalizing retention, shares, saves, engagement relative to audience size, and historical baselines into `creator_learning_affinities` with human-approved scoring weight updates.
- **Acceptance Criteria:** Generated scripts match active `PersonaVersion` language/tone and cite source evidence; creator-specific affinities influence ranking only after human review/backtest approval.

## Phase 5 — Revenue OS & Revenue Analytics *(Original Phases 10–11)*
- **Objectives:** Brand & Agency CRM, Contacts, flexible Sponsorship Deal pipeline & Deliverables, Indian GST calculator (`Decimal` precision: CGST/SGST/IGST, inclusive/exclusive, GST vs non-GST, audited overrides subject to CA review), immutable issued Invoices + Credit Notes + audited Cancellations, source-of-truth Payment Ledger (`cash_received` vs `tds_deducted`, partial payments, reversals/refunds), idempotent Reminder drafts & opt-in external sending, strictly separated Contracted/Invoiced/Collected/Outstanding/Forecasted analytics and payment aging.
- **Acceptance Criteria:** GST rounding tests pass to 2 decimal places (`ROUND_HALF_UP`); ledger reconciliation proves zero discrepancy; `DELETE` revoked on financial ledger tables.

## Phase 6 — SaaS Commercialization *(Original Phase 12)*
- **Objectives:** Subscription plans & `Entitlement` enforcement across modules/quotas, usage metering dashboard, billing provider adapter (Stripe/Razorpay webhook handling), Platform Admin tenant management & AI cost overview.
- **Acceptance Criteria:** Quota enforcement cleanly blocks/prompts upgrade when limits are reached; webhook idempotency verified against replay attacks.

## Phase 7 — Local Validation, Production Hardening & Deployment *(Original Phase 13)*
- **Objectives:** End-to-end local soak validation, live VPS hardware verification (`vps-capacity.md`), production Ollama model benchmarking (RAM, latency, quality, disk) with owner approval, production Docker Compose (`Caddy/Nginx` HTTPS, resource limits, log rotation), automated encrypted backups + verified restore drill, load/security audit, alerting, runbooks.
- **Acceptance Criteria:** Backup restore tested onto clean instance; HTTPS A+ / security headers verified; 72-hour soak test passes cleanly.

---

## Historical MVP Recommendation Reference
- **Intelligence Core MVP (Consolidated Phases 0–3):** Foundation + Security, Onboarding & Persona, Tier-1 Discovery & 6-day Trends, 1,000 → 100 → Top ≤10 Recommendations.
- **Revenue MVP (Consolidated Phase 5):** Deals, GST Invoices, Source-of-Truth Payment Ledger, Reminder Drafts, Monthly Revenue Analytics.
- **Deferred Until Validated:** Live Stripe/Razorpay billing (Consolidated Phase 6), paid X/TikTok/Reddit commercial APIs, and automated ML weight auto-tuning.
