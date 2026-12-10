# ContentOS — Phase 2 Technical Design: Authentication & Multi-Tenancy

**Phase:** 2 — Authentication & Multi-Tenancy  
**Baseline Commit:** `98eda647d72bf6e21dd460f47b164318b0210bdc`  
**Organization:** Nightclub  
**AI Policy:** Local Ollama-first (`CLOUD_AI_ENABLED=false`); Phase 2 does not implement AI features.

---

## 1. Architecture Overview
Phase 2 builds the identity, session, organization, workspace, RBAC, invitation, audit, and database isolation layers inside the existing FastAPI modular monolith (`apps/api/src/contentos/core/` + `infra/`) and Next.js 15 App Router frontend (`apps/web/`). No AI agents, onboarding wizards, discovery connectors, or Revenue OS features are introduced in Phase 2.

---

## 2. Authentication Architecture

```mermaid
sequenceDiagram
    autonumber
    actor U as User (Browser)
    participant W as Next.js Web (In-Memory Access Token)
    participant A as FastAPI Auth API
    participant R as Redis (Rate Limit / Mail Capture)
    participant P as PostgreSQL (Argon2id + Sessions)

    U->>W: Submit Registration / Login
    W->>A: POST /api/v1/auth/login (credentials)
    A->>R: Check progressive rate limit
    A->>P: Verify Argon2id hash & active/verified state
    A->>P: Create user_session + refresh_token hash + audit_log
    A-->>W: 200 OK { access_token (15m JWT) } + Set-Cookie: HttpOnly refresh_token
    W->>A: GET /api/v1/auth/me (Authorization: Bearer access_token)
    A-->>W: Safe user profile, orgs, workspaces, effective permissions
```

- **Password Hashing:** Argon2id (`argon2-cffi`, OWASP-recommended parameters). Plaintext passwords and hashes are never logged or returned.
- **Email Normalization & Policy:** Lowercased/trimmed `email`; generic authentication error messages on login/forgot-password to prevent user enumeration.

---

## 3. Token Lifecycle (JWT + Refresh-Token Rotation)

```mermaid
sequenceDiagram
    autonumber
    participant W as Next.js Client (Memory Only)
    participant A as FastAPI /auth/refresh
    participant DB as PostgreSQL (user_sessions + refresh_tokens)

    W->>A: POST /api/v1/auth/refresh (HttpOnly Cookie)
    A->>DB: SELECT refresh_token WHERE token_hash = SHA256(raw) FOR UPDATE
    alt Active, unused token in valid session
        A->>DB: Mark current token used_at=now(), insert rotated refresh_token
        A->>DB: Emit AUTH_REFRESH_ROTATED audit_log
        A-->>W: 200 OK { new access_token (15m) } + Set-Cookie: rotated refresh_token
    else Token already used (REUSE DETECTED)
        A->>DB: Revoke ENTIRE token_family_id & user_session
        A->>DB: Emit SECURITY_REFRESH_TOKEN_REUSE_DETECTED audit_log
        A-->>W: 401 Unauthorized + Clear Cookie
    end
```

- **Access JWT:** 15-minute expiry, fixed `HS256` algorithm (`alg=none` rejected), key-rotation support via `kid` + key map (`JWT_SIGNING_KEYS`), required claims `sub`, `session_id`, `iat`, `nbf`, `exp`, `iss`, `aud`, `jti`. Zero sensitive data or trusted role claims in JWT.
- **Refresh Cookie:** Cryptographically random 256-bit token; only `SHA-256` hash persisted in `refresh_tokens`; `HttpOnly`, `SameSite=Lax`, `Secure` in production, path `/api/v1/auth`. Never stored in `localStorage` or `sessionStorage`.

---

## 4. Session Lifecycle
- Sessions reside in `user_sessions` (`token_family_id`, `ip_masked`, `user_agent`, `expires_at`, `last_active_at`, `revoked_at`, `revoked_reason`).
- Single-session logout (`POST /auth/logout`), selective session revocation (`DELETE /users/me/sessions/{session_id}`), and global revocation (`POST /auth/logout-all` and automatic on password reset) immediately invalidate all active sessions and refresh tokens.

---

## 5. Password Reset & Email Verification Architecture
- Cryptographically random 256-bit tokens hashed with `SHA-256` in `email_verifications` and `password_resets` (`consumed_at`, short TTL, single-use, Redis rate-limited).
- **Email Delivery Constraint:** Provider-neutral `EmailSender` protocol. Development/test environments use `InMemoryTestEmailAdapter` / local file-free capture buffer for automated verification without external SMTP or paid services. Production delivery remains disabled until an approved sender is configured.

---

## 6. Organization & 7. Workspace Hierarchy

```mermaid
flowchart TD
    Platform["ContentOS Platform (platform_admin flag on users)"] --> User["User (users)"]
    User --> Org["Organization (organizations)"]
    Org --> OrgMem["Organization Memberships (organization_memberships)"]
    Org --> WsA["Workspace A (workspaces)"]
    Org --> WsB["Workspace B (workspaces)"]
    WsA --> WsMemA["Workspace Memberships (workspace_memberships)"]
    WsB --> WsMemB["Workspace Memberships (workspace_memberships)"]
    Org --> Inv["Invitations (invitations)"]
    Org --> Audit["Audit Logs (audit_logs - Append-Only)"]
```

- Registration atomically creates `User` → `Organization` → `organization_memberships(org_owner)` → default `Workspace` → `workspace_memberships(creator)` + `AuditLog` + `EmailVerification` inside a single DB transaction.
- Last active `org_owner` cannot be demoted or removed.

---

## 8. Split Membership Data Model
No single `memberships` table is used:
1. **`organization_memberships`**: `(id, organization_id, user_id, role IN ('org_owner','org_admin','finance_manager','member'), status, invited_by, joined_at, ...)` with `UNIQUE(organization_id, user_id)` and `UNIQUE(organization_id, id)`.
2. **`workspace_memberships`**: `(id, organization_id, workspace_id, user_id, role IN ('creator','manager','viewer'), status, invited_by, joined_at, ...)` with `UNIQUE(workspace_id, user_id)`, composite FK `(organization_id, workspace_id) → workspaces(organization_id, id)`, and composite FK `(organization_id, user_id) → organization_memberships(organization_id, user_id)`.

---

## 9. RBAC Permission Matrix & Taxonomy Reconciliation

```mermaid
flowchart LR
    Req["Authenticated Request"] --> CheckUser["1. Valid JWT + Active Session"]
    CheckUser --> CheckOrg["2. Active organization_memberships?"]
    CheckOrg -->|No| Deny403["403 Forbidden + Audit"]
    CheckOrg -->|Yes| CheckWs["3. Active workspace_memberships (or org_owner/org_admin)?"]
    CheckWs -->|No| Deny403
    CheckWs -->|Yes| Eval["4. Union of Org Role + Active Workspace Role Permissions"]
    Eval --> Match{"Required Permission Present?"}
    Match -->|No| Deny403
    Match -->|Yes| Allow["Execute Scoped Operation"]
```

- **Role Taxonomy Reconciliation:**
  - The 7 application/RBAC roles are `platform_admin`, `org_owner`, `org_admin`, `finance_manager`, `creator`, `manager`, `viewer`.
  - **`member`** in `organization_memberships` is the **baseline non-privileged organization membership role** allowing a user to belong to an organization and hold workspace-scoped roles (`creator`, `manager`, `viewer`) without inheriting admin or finance privileges.
  - `platform_admin` is a boolean flag on `users` (`is_platform_admin`), not an org role, and grants zero automatic access to private tenant financial data.
  - Full permission table documented in [phase-2-rbac-matrix.md](../security/phase-2-rbac-matrix.md).

---

## 10. Tenant Context Resolution

```mermaid
sequenceDiagram
    autonumber
    participant C as Client Request (Bearer JWT + X-Workspace-Id)
    participant D as FastAPI TenantContext Dependency
    participant DB as PostgreSQL (contentos_app, FORCE RLS)

    C->>D: Request with JWT + X-Workspace-Id (optional X-Organization-Id)
    D->>D: Validate JWT signature, claims, expiry
    D->>DB: BEGIN; SELECT set_config('app.current_user_id', user_id, true)
    D->>DB: Verify active session & user in user_sessions/users
    D->>DB: Resolve workspace & verify organization_memberships + workspace_memberships
    D->>D: Reject if client X-Organization-Id mismatches verified workspace.organization_id (403)
    D->>DB: SELECT set_config('app.current_org_id', org_id, true)
    D->>DB: SELECT set_config('app.current_workspace_id', ws_id, true)
    D->>DB: Execute scoped repository operations under FORCE RLS
    D->>DB: COMMIT / ROLLBACK (transaction-local GUCs reset automatically)
```

---

## 11. PostgreSQL RLS Policy Architecture & 12. Database Roles

```mermaid
flowchart TD
    Migrator["contentos_migrator (Owner / Runs Alembic)"] -->|Owns Schema & Policies| Tables["Tenant Tables (ENABLE + FORCE RLS)"]
    App["contentos_app (Runtime Role: NOSUPERUSER, NOBYPASSRLS)"] -->|Transaction-local set_config| Tables
    Tables -->|No context set| Zero["0 Rows Returned (Fail Closed)"]
    Tables -->|Org A set| OnlyA["Only Org A Rows Visible"]
    Tables -->|Org B set| OnlyB["Only Org B Rows Visible"]
```

- Every tenant-owned table (`organizations`, `workspaces`, `organization_memberships`, `workspace_memberships`, `invitations`, `audit_logs`) enables `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`.
- `contentos_app` is `NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`; `audit_logs` grants `SELECT, INSERT` only (`UPDATE` and `DELETE` revoked).
- **Global Catalog Exception:** Future Phase 4 discovery catalog tables (`discovered_content`) are platform-shared and will not receive tenant RLS; no Phase 4 tables are created in Phase 2.
- Full policy definitions and verification rules are documented in [phase-2-rls-verification.md](../security/phase-2-rls-verification.md).

---

## 13. API Contracts (`/api/v1`)
Implements all route groups from Section 12.1: `/auth/*` (register, login, refresh, logout, logout-all, me, verify-email, resend-verification, forgot-password, reset-password), `/users/me*` (profile, sessions), `/organizations*`, `/workspaces*`, `/organizations/{id}/members*`, `/invitations*`, `/organizations/{id}/audit-logs`, plus a scoped `/finance/ping` permission-verification stub (`finance:read`)? Wait — or test `finance:read` via dedicated RBAC endpoint / permission evaluator without implementing Revenue OS! Note: keeping an explicit permission-protected test/status route or testing `/api/v1/organizations/{id}/finance-status`? Better: don't invent premature Revenue routes — test `require_permission("finance:read")` directly in unit/integration tests AND on a minimal permission probe or `/organizations/{id}/audit-logs` + permission engine matrix tests, avoiding premature Revenue OS business logic! Wait: Journey E says *"Create users with Creator and Viewer roles. Attempt finance API access. Verify access is denied."* Let's include a tiny read-only `GET /api/v1/organizations/{organization_id}/finance-access-check` (or `GET /api/v1/permissions/check`) gated by `require_permission("finance:read")` so Journey E can test real HTTP 403/200 enforcement on finance permission without prematurely implementing Revenue OS!

---

## 14. Frontend Route Architecture & 15. Authentication UI Flows
Aligned strictly with `design.md`:
- Public Auth Shell: `/login`, `/register`, `/verify-email`, `/forgot-password`, `/reset-password` (plus `/invitations/accept` for invite link acceptance!).
- Authenticated Application Shell (`/app/*`): Redirects unauthenticated users to `/login?next=...` (safe internal path allowlist only), provides Organization & Workspace Switchers (verifying via backend `/workspaces/{id}/select` and clearing cached state), User Menu, and Account pages:
  - `/app/account/profile`
  - `/app/account/organization`
  - `/app/account/team`
  - `/app/account/security`

---

## 16. Team Invitation Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor Admin as Org Owner / Org Admin
    participant API as FastAPI Invitations API
    participant DB as PostgreSQL (invitations + RLS)
    actor Invitee as Invited User

    Admin->>API: POST /organizations/{id}/invitations (email, org_role, workspace_assignments)
    API->>API: Verify team:invite & role ceiling (cannot invite higher than self or org_owner/platform_admin)
    API->>DB: Insert pending invitation (token_hash = SHA256(token), partial unique index)
    API->>DB: Emit INVITATION_CREATED audit_log
    Invitee->>API: POST /invitations/accept (token, authenticated matching email)
    API->>DB: set_config('app.current_invite_token_hash', hash, true)
    API->>DB: Verify pending, unexpired, email-matched invitation
    API->>DB: set_config('app.current_org_id', inv.organization_id, true)
    API->>DB: Create organization_memberships + workspace_memberships, mark accepted
    API->>DB: Emit INVITATION_ACCEPTED & MEMBERSHIP_CREATED audit_logs
```

---

## 17. Audit Event Design
Append-only `audit_logs` recording all authentication, organization, workspace, invitation, membership, and security events (`login_failed`, `permission_denied`, `cross_tenant_attempt`, `refresh_token_reuse_detected`, `privilege_escalation_attempt`) with masked IP (`192.168.1.0/24` / `x.x.x.0`), `correlation_id`, and redacted metadata.

---

## 18. Threat Model & Mitigations
Updated in [docs/security/threat-model.md](../security/threat-model.md) covering T1 (Cross-Tenant Leakage), T2 (Privilege Escalation), T3 (Credential Theft & Session Hijacking), T4 (Brute Force & Account Enumeration), T5 (CSRF & Open Redirects), T6 (Invitation Abuse), and T7 (Audit Log Tampering).

---

## 19. Testing Strategy
- Unit tests (Argon2id, JWT, rotation/reuse, RBAC permission matrix).
- API integration tests (auth, orgs, workspaces, invitations, audit logs).
- Live PostgreSQL RLS tests executed as `contentos_app` (`relrowsecurity=true`, `relforcerowsecurity=true`, `rolbypassrls=false`).
- Connection-pooling isolation tests (`pool_size=2, max_overflow=0` interleaving Tenant A, Tenant B, rollbacks, exceptions, unset context).
- Frontend Vitest suites + Playwright E2E Journeys A–F.

---

## 20. Migration & Rollback Strategy
- Additive migration `0002_phase2_auth_multi_tenancy.py` (never modifies `0001_phase1_foundation_baseline.py`).
- Executed as `contentos_migrator` with explicit reversible `downgrade()` dropping RLS policies, Phase 2 tables, and privileges cleanly on disposable test databases (`upgrade head` → `downgrade 0001_phase1_foundation` → `upgrade head`).
