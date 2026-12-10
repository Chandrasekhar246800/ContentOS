# ContentOS — Phase 2 PostgreSQL RLS & Role Verification Specification

**Database Engine:** PostgreSQL 16.16 (`pgvector/pgvector:pg16`)  
**Migration Owner Role:** `contentos_migrator`  
**Runtime Application Role:** `contentos_app` (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION`)

---

## 1. Protected Tenant Tables & Policy Matrix

| Table | `ENABLE RLS` | `FORCE RLS` | Fail-Closed Context Keys | `contentos_app` Privileges |
|---|---|---|---|---|
| `organizations` | Yes | Yes | `app.current_org_id`, `app.current_user_id` | `SELECT, INSERT, UPDATE` |
| `workspaces` | Yes | Yes | `app.current_org_id`, `app.current_user_id` | `SELECT, INSERT, UPDATE` |
| `organization_memberships` | Yes | Yes | `app.current_org_id`, `app.current_user_id` | `SELECT, INSERT, UPDATE, DELETE` |
| `workspace_memberships` | Yes | Yes | `app.current_org_id`, `app.current_workspace_id`, `app.current_user_id` | `SELECT, INSERT, UPDATE, DELETE` |
| `invitations` | Yes | Yes | `app.current_org_id`, `app.current_invite_token_hash` | `SELECT, INSERT, UPDATE` |
| `audit_logs` | Yes | Yes | `app.current_org_id`, `app.current_user_id` | **`SELECT, INSERT` ONLY** (append-only) |

### Identity & Session Tables (User-Scoped / Pre-Tenant Auth)
`users`, `user_sessions`, `refresh_tokens`, `email_verifications`, and `password_resets` are user-identity/authentication tables accessed during unauthenticated login, token refresh, verification, and password reset flows and are strictly scoped by backend authentication services and parameterized queries (never returning password hashes or token hashes).

---

## 2. Transaction-Local Setting Contract
Every authenticated/tenant-scoped transaction executes:
```sql
SELECT set_config('app.current_user_id', :user_id, true);
SELECT set_config('app.current_org_id', :organization_id, true);
SELECT set_config('app.current_workspace_id', :workspace_id, true);
```
Because `is_local = true`, PostgreSQL automatically clears all three settings on `COMMIT` or `ROLLBACK`. Pooled SQLAlchemy connections never retain previous tenant state.

---

## 3. Observed Verification Results (`tests/security/test_phase2_rls_and_pooling.py` & `tests/security/test_phase2_idor.py`)

Verified against live PostgreSQL 16.16 (`pgvector/pgvector:pg16`, port `127.0.0.1:5433`) and FastAPI runtime on 2026-12-10/11:

1. **Role Attributes Verified (`test_postgres_role_privileges_and_forced_rls_flags`):** `current_user = contentos_app`, `rolsuper = false`, `rolbypassrls = false`, `rolcreatedb = false`, `rolcreaterole = false`.
2. **Table Ownership & Forced RLS Verified:** `organizations`, `workspaces`, `organization_memberships`, `workspace_memberships`, `invitations`, and `audit_logs` all report `relrowsecurity = true`, `relforcerowsecurity = true`, and owner `contentos_migrator` (`relowner != 'contentos_app'`).
3. **Fail-Closed Empty Context Verified (`test_rls_fail_closed_cross_tenant_isolation_and_append_only_audit_logs`):** Querying all 6 tenant tables via `contentos_app` with cleared/unset `app.current_org_id` and `app.current_user_id` returns `0` rows on every table.
4. **Cross-Tenant DML Isolation Verified:** Under Tenant A context, `SELECT` across all 6 tables returns strictly Tenant A rows, cross-tenant `UPDATE` on Tenant B's org affects `0` rows, and cross-tenant `INSERT` raises PostgreSQL `InsufficientPrivilegeError` (`new row violates row-level security policy`).
5. **Append-Only `audit_logs` Verified:** Direct `UPDATE` and `DELETE` attempts on `audit_logs` via `contentos_app` fail with PostgreSQL `InsufficientPrivilegeError` (`permission denied for table audit_logs`).
6. **Constrained Pool Interleaving Verified (`pool_size=2, max_overflow=0`):** Interleaved Tenant A -> Unset Context (`[]`) -> Tenant B + `ROLLBACK` -> Unset Context (`[]`) -> Tenant A + `ROLLBACK` -> Unset Context (`[]`) -> Tenant B -> Tenant A across pooled asyncpg connections confirmed zero leaked GUCs (`current_setting('app.current_org_id', true)` empty on fresh checkout).
7. **HTTP Cross-Tenant IDOR Matrix Verified (`tests/security/test_phase2_idor.py`):** 16 cross-tenant requests (orgs, workspaces, members, invitations, audit logs, finance-access-check, workspace selection) plus cross-tenant `X-Workspace-Id` spoofing returned `403`, and cross-user session deletion returned `404`.
