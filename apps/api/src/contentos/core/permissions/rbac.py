"""Centralized RBAC permissions, role mappings, and authority guards."""

from __future__ import annotations

from enum import StrEnum


class Permission(StrEnum):
    ORGANIZATION_READ = "organization:read"
    ORGANIZATION_UPDATE = "organization:update"
    ORGANIZATION_DELETE = "organization:delete"
    WORKSPACE_READ = "workspace:read"
    WORKSPACE_CREATE = "workspace:create"
    WORKSPACE_UPDATE = "workspace:update"
    TEAM_READ = "team:read"
    TEAM_INVITE = "team:invite"
    TEAM_MANAGE_ROLES = "team:manage_roles"
    TEAM_REVOKE = "team:revoke"
    PROFILE_READ = "profile:read"
    PROFILE_UPDATE = "profile:update"
    SESSION_READ = "session:read"
    SESSION_REVOKE = "session:revoke"
    AUDIT_READ = "audit:read"
    FINANCE_READ = "finance:read"
    FINANCE_WRITE = "finance:write"
    FINANCE_INVOICE_WRITE = "finance:invoice:write"
    FINANCE_PAYMENT_WRITE = "finance:payment:write"
    CREATOR_READ = "creator:read"
    CREATOR_WRITE = "creator:write"
    PERSONA_READ = "persona:read"
    PERSONA_WRITE = "persona:write"
    PERSONA_LOCK = "persona:lock"
    PERSONA_ROLLBACK = "persona:rollback"
    PERSONA_AI_REFINE = "persona:ai_refine"


ORG_ROLES: frozenset[str] = frozenset({"org_owner", "org_admin", "finance_manager", "member"})
WORKSPACE_ROLES: frozenset[str] = frozenset({"creator", "manager", "viewer"})
INVITABLE_ORG_ROLES: frozenset[str] = frozenset({"org_admin", "finance_manager", "member"})

_BASE_SELF_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.PROFILE_READ,
        Permission.PROFILE_UPDATE,
        Permission.SESSION_READ,
        Permission.SESSION_REVOKE,
        Permission.ORGANIZATION_READ,
    }
)

ORG_ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "org_owner": frozenset(Permission),
    "org_admin": frozenset(p for p in Permission if p != Permission.ORGANIZATION_DELETE),
    "finance_manager": _BASE_SELF_PERMISSIONS
    | frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.AUDIT_READ,
            Permission.FINANCE_READ,
            Permission.FINANCE_WRITE,
            Permission.FINANCE_INVOICE_WRITE,
            Permission.FINANCE_PAYMENT_WRITE,
            Permission.CREATOR_READ,
            Permission.PERSONA_READ,
        }
    ),
    # Baseline organization membership role: grants no admin or financial privileges
    "member": _BASE_SELF_PERMISSIONS,
}

WORKSPACE_ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "manager": frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.WORKSPACE_UPDATE,
            Permission.TEAM_READ,
            Permission.CREATOR_READ,
            Permission.CREATOR_WRITE,
            Permission.PERSONA_READ,
            Permission.PERSONA_WRITE,
            Permission.PERSONA_LOCK,
            Permission.PERSONA_ROLLBACK,
            Permission.PERSONA_AI_REFINE,
            # Limited non-ledger deal/CRM permissions in Phase 10+ (never invoice/payment write)
        }
    ),
    "creator": frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.CREATOR_READ,
            Permission.CREATOR_WRITE,
            Permission.PERSONA_READ,
            Permission.PERSONA_WRITE,
            Permission.PERSONA_LOCK,
            Permission.PERSONA_ROLLBACK,
            Permission.PERSONA_AI_REFINE,
        }
    ),
    "viewer": frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.CREATOR_READ,
            Permission.PERSONA_READ,
        }
    ),
}

ORG_ROLE_RANK: dict[str, int] = {
    "member": 10,
    "finance_manager": 20,
    "org_admin": 30,
    "org_owner": 40,
}


def compute_effective_permissions(
    *,
    org_role: str | None,
    workspace_role: str | None,
) -> frozenset[Permission]:
    """Compute union of permissions from verified org and workspace roles."""
    perms: set[Permission] = set()
    if org_role and org_role in ORG_ROLE_PERMISSIONS:
        perms.update(ORG_ROLE_PERMISSIONS[org_role])
    if workspace_role and workspace_role in WORKSPACE_ROLE_PERMISSIONS:
        perms.update(WORKSPACE_ROLE_PERMISSIONS[workspace_role])
    return frozenset(perms)


def can_assign_org_role(*, actor_org_role: str, target_org_role: str) -> bool:
    """Enforce role assignment ceiling (org_admin cannot assign org_owner)."""
    if actor_org_role == "org_owner":
        return target_org_role in ORG_ROLES
    if actor_org_role == "org_admin":
        return target_org_role in INVITABLE_ORG_ROLES
    return False


def can_modify_target_member(*, actor_org_role: str, target_current_org_role: str) -> bool:
    """Prevent non-owners from modifying an org_owner or higher-ranked member."""
    if actor_org_role == "org_owner":
        return True
    if actor_org_role == "org_admin":
        return ORG_ROLE_RANK.get(target_current_org_role, 99) < ORG_ROLE_RANK["org_owner"]
    return False
