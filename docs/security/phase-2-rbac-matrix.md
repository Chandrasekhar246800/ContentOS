# ContentOS — Phase 2 RBAC Permission Matrix

**Reconciliation Note:** ContentOS defines **7 application roles** (`platform_admin`, `org_owner`, `org_admin`, `finance_manager`, `creator`, `manager`, `viewer`) plus **`member`** as the baseline non-privileged organization membership role in `organization_memberships`. Users with `organization_memberships.role = 'member'` receive only their active `workspace_memberships.role` (`creator`, `manager`, or `viewer`) permissions within assigned workspaces.

---

## 1. Permission Definitions

| Permission | Description |
|---|---|
| `organization:read` | View organization details and workspace list |
| `organization:update` | Update organization metadata (`name`, `default_currency`, `gstin`) |
| `organization:delete` | Soft-delete or transfer organization ownership (owner only) |
| `workspace:read` | View workspace details |
| `workspace:create` | Create new workspaces inside organization |
| `workspace:update` | Update workspace metadata |
| `team:read` | View organization members and pending invitations |
| `team:invite` | Create, resend, and revoke team invitations |
| `team:manage_roles` | Change member roles (bounded by caller authority & last-owner guard) |
| `team:revoke` | Remove/suspend memberships (bounded by last-owner guard) |
| `profile:read` | Read own user profile |
| `profile:update` | Update own user profile and password |
| `session:read` | List own active sessions |
| `session:revoke` | Revoke own sessions |
| `audit:read` | View organization audit logs |
| `finance:read` | Read financial summaries, deals/invoices/reports (Phase 10+ endpoints; verified in Phase 2) |
| `finance:write` | Manage deals & non-ledger financial workflows |
| `finance:invoice:write` | Create, issue, and manage invoices & credit notes |
| `finance:payment:write` | Record payments, TDS, and reversals |

---

## 2. Role-to-Permission Matrix

| Permission | `org_owner` | `org_admin` | `finance_manager` | `member` (org baseline) | `manager` (workspace) | `creator` (workspace) | `viewer` (workspace) | `platform_admin` (system flag) |
|---|---|---|---|---|---|---|---|---|
| `organization:read` | Yes | Yes | Yes | Yes | Yes (via org) | Yes (via org) | Yes (via org) | System metadata only |
| `organization:update` | Yes | Yes | No | No | No | No | No | No |
| `organization:delete` | Yes | No | No | No | No | No | No | No |
| `workspace:read` | Yes | Yes | Yes | Assigned only | Assigned | Assigned | Assigned | No |
| `workspace:create` | Yes | Yes | No | No | No | No | No | No |
| `workspace:update` | Yes | Yes | No | No | Assigned | No | No | No |
| `team:read` | Yes | Yes | No | No | Yes (workspace) | No | No | No |
| `team:invite` | Yes | Yes | No | No | No | No | No | No |
| `team:manage_roles` | Yes | Yes (non-owner) | No | No | No | No | No | No |
| `team:revoke` | Yes | Yes (non-owner) | No | No | No | No | No | No |
| `profile:read` / `update` | Yes (own) | Yes (own) | Yes (own) | Yes (own) | Yes (own) | Yes (own) | Yes (own) | Yes (own) |
| `session:read` / `revoke` | Yes (own) | Yes (own) | Yes (own) | Yes (own) | Yes (own) | Yes (own) | Yes (own) | Yes (own) |
| `audit:read` | Yes | Yes | Yes (financial scope) | No | No | No | No | System logs only |
| `finance:read` | Yes | Yes | Yes | No | Limited (deals/CRM) | **Denied** | **Denied** | **Denied** |
| `finance:write` | Yes | Yes | Yes | No | Limited (deals/CRM) | **Denied** | **Denied** | **Denied** |
| `finance:invoice:write` | Yes | Yes | Yes | No | **Denied** | **Denied** | **Denied** | **Denied** |
| `finance:payment:write` | Yes | Yes | Yes | No | **Denied** | **Denied** | **Denied** | **Denied** |

---

## 3. Authority Hierarchy Rules
1. **No Self-Promotion:** Users cannot modify their own `organization_memberships.role` or `workspace_memberships.role`.
2. **Authority Ceiling:** An `org_admin` cannot assign `org_owner` or modify an existing `org_owner`. Invitations can never grant `org_owner` or `platform_admin`.
3. **Last-Owner Protection:** Any demotion or removal that would reduce active `org_owner` count in an organization below `1` is rejected with `409 Conflict`.
4. **Effective Permission Calculation:** `effective_permissions = ORG_ROLE_PERMISSIONS[org_role] | WORKSPACE_ROLE_PERMISSIONS[workspace_role]`. Thus a `creator` who *also* holds `organization_memberships.role = 'finance_manager'` receives finance access from their org role, while a `creator` with `member` org role is strictly denied finance access.
