"""Centralized authentication, TenantContext, and RBAC dependencies."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.core.models import (
    Organization,
    OrganizationMembership,
    User,
    UserSession,
    Workspace,
    WorkspaceMembership,
)
from contentos.core.permissions.rbac import Permission, compute_effective_permissions
from contentos.infra.config import Settings
from contentos.infra.db import get_db_session
from contentos.infra.rls import set_rls_tenant_context, set_rls_user_context
from contentos.infra.security import InvalidTokenError, decode_access_token


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    user_id: uuid.UUID
    email: str
    full_name: str
    timezone: str
    is_verified: bool
    is_active: bool
    is_platform_admin: bool
    session_id: uuid.UUID
    correlation_id: str | None
    client_ip: str | None


@dataclass(frozen=True, slots=True)
class TenantContext:
    user: AuthenticatedUser
    organization_id: uuid.UUID
    workspace_id: uuid.UUID | None
    org_role: str
    workspace_role: str | None
    effective_permissions: frozenset[Permission]


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Provide request-scoped AsyncSession."""
    async for session in get_db_session(request.app.state.db_session_factory):
        yield session


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]


def _extract_client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header.",
        )
    return parts[1].strip()


async def require_authenticated_user(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
    session: AsyncSession = Depends(get_db),
) -> AuthenticatedUser:
    """Validate Bearer JWT, confirm active UserSession & User, and set RLS user context."""
    settings = get_app_settings(request)
    token = _extract_bearer_token(authorization)
    try:
        claims = decode_access_token(token, settings)
        user_id = uuid.UUID(str(claims["sub"]))
        session_id = uuid.UUID(str(claims["session_id"]))
    except (InvalidTokenError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    now = datetime.now(UTC)
    stmt = (
        select(User, UserSession)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            User.id == user_id,
            User.deleted_at.is_(None),
            User.is_active.is_(True),
            UserSession.id == session_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or revoked.",
        )

    user: User = row[0]
    user_session: UserSession = row[1]
    user_session.last_active_at = now
    await set_rls_user_context(session, user.id)

    return AuthenticatedUser(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        timezone=user.timezone,
        is_verified=user.is_verified,
        is_active=user.is_active,
        is_platform_admin=user.is_platform_admin,
        session_id=user_session.id,
        correlation_id=getattr(request.state, "correlation_id", None),
        client_ip=_extract_client_ip(request),
    )


async def resolve_organization_context(
    *,
    organization_id: uuid.UUID,
    user: AuthenticatedUser,
    session: AsyncSession,
    workspace_id: uuid.UUID | None = None,
    scope_rls_to_workspace: bool = True,
) -> TenantContext:
    """Verify active org membership (and optional workspace), then bind transaction-local RLS."""
    stmt = (
        select(Organization, OrganizationMembership)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .where(
            Organization.id == organization_id,
            Organization.deleted_at.is_(None),
            Organization.status == "active",
            OrganizationMembership.user_id == user.user_id,
            OrganizationMembership.status == "active",
        )
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        await record_audit_event(
            session,
            action="security.cross_tenant_or_unauthorized_org_access",
            resource_type="organization",
            resource_id=str(organization_id),
            organization_id=None,
            actor_user_id=user.user_id,
            result="denied",
            metadata={"attempted_organization_id": str(organization_id)},
            correlation_id=user.correlation_id,
            raw_ip=user.client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have active access to this organization.",
        )

    org_membership: OrganizationMembership = row[1]
    ws_role: str | None = None

    if workspace_id is not None:
        ws = (
            await session.execute(
                select(Workspace).where(
                    Workspace.id == workspace_id,
                    Workspace.organization_id == organization_id,
                    Workspace.deleted_at.is_(None),
                    Workspace.status == "active",
                )
            )
        ).scalar_one_or_none()
        if ws is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Workspace does not belong to the active organization.",
            )

        wm = (
            await session.execute(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == workspace_id,
                    WorkspaceMembership.organization_id == organization_id,
                    WorkspaceMembership.user_id == user.user_id,
                    WorkspaceMembership.status == "active",
                )
            )
        ).scalar_one_or_none()

        if wm is None and org_membership.role not in ("org_owner", "org_admin"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have active access to this workspace.",
            )
        ws_role = wm.role if wm is not None else None

    await set_rls_tenant_context(
        session,
        organization_id=organization_id,
        workspace_id=workspace_id if scope_rls_to_workspace else None,
        user_id=user.user_id,
    )

    effective = compute_effective_permissions(
        org_role=org_membership.role,
        workspace_role=ws_role,
    )
    return TenantContext(
        user=user,
        organization_id=organization_id,
        workspace_id=workspace_id,
        org_role=org_membership.role,
        workspace_role=ws_role,
        effective_permissions=effective,
    )


async def get_organization_context(
    organization_id: uuid.UUID,
    user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> TenantContext:
    """Resolve verified organization context from path organization_id."""
    parsed_ws: uuid.UUID | None = None
    if x_workspace_id:
        try:
            parsed_ws = uuid.UUID(x_workspace_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-Workspace-Id header.",
            ) from exc
    return await resolve_organization_context(
        organization_id=organization_id,
        user=user,
        session=session,
        workspace_id=parsed_ws,
        scope_rls_to_workspace=False,
    )


async def get_tenant_context(
    user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
) -> TenantContext:
    """Resolve authoritative organization + workspace TenantContext from X-Workspace-Id."""
    if not x_workspace_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Workspace-Id header is required.",
        )
    try:
        workspace_id = uuid.UUID(x_workspace_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid X-Workspace-Id header.",
        ) from exc

    # Resolve workspace via user's membership (or org_owner/org_admin org membership)
    ws_stmt = (
        select(Workspace, OrganizationMembership, WorkspaceMembership)
        .join(
            OrganizationMembership,
            (OrganizationMembership.organization_id == Workspace.organization_id)
            & (OrganizationMembership.user_id == user.user_id)
            & (OrganizationMembership.status == "active"),
        )
        .outerjoin(
            WorkspaceMembership,
            (WorkspaceMembership.workspace_id == Workspace.id)
            & (WorkspaceMembership.user_id == user.user_id)
            & (WorkspaceMembership.status == "active"),
        )
        .where(
            Workspace.id == workspace_id,
            Workspace.deleted_at.is_(None),
            Workspace.status == "active",
        )
    )
    row = (await session.execute(ws_stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace access denied.",
        )

    ws: Workspace = row[0]
    org_mem: OrganizationMembership = row[1]
    ws_mem: WorkspaceMembership | None = row[2]

    if x_organization_id:
        try:
            claimed_org_id = uuid.UUID(x_organization_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid X-Organization-Id header.",
            ) from exc
        if claimed_org_id != ws.organization_id:
            await set_rls_tenant_context(
                session,
                organization_id=ws.organization_id,
                user_id=user.user_id,
            )
            await record_audit_event(
                session,
                action="security.cross_tenant_header_mismatch",
                resource_type="workspace",
                resource_id=str(workspace_id),
                organization_id=ws.organization_id,
                actor_user_id=user.user_id,
                result="denied",
                metadata={
                    "claimed_organization_id": str(claimed_org_id),
                    "actual_organization_id": str(ws.organization_id),
                },
                correlation_id=user.correlation_id,
                raw_ip=user.client_ip,
            )
            await session.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization and workspace mismatch.",
            )

    if ws_mem is None and org_mem.role not in ("org_owner", "org_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace membership required.",
        )

    return await resolve_organization_context(
        organization_id=ws.organization_id,
        user=user,
        session=session,
        workspace_id=ws.id,
    )


def require_org_permission(
    permission: Permission,
) -> Callable[..., Coroutine[Any, Any, TenantContext]]:
    """Dependency enforcing a permission against verified organization TenantContext."""

    async def _checker(
        ctx: TenantContext = Depends(get_organization_context),
        session: AsyncSession = Depends(get_db),
    ) -> TenantContext:
        if permission not in ctx.effective_permissions:
            await record_audit_event(
                session,
                action="security.permission_denied",
                resource_type="permission",
                resource_id=permission.value,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user.user_id,
                result="denied",
                metadata={
                    "required_permission": permission.value,
                    "org_role": ctx.org_role,
                    "workspace_role": ctx.workspace_role,
                },
                correlation_id=ctx.user.correlation_id,
                raw_ip=ctx.user.client_ip,
            )
            await session.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission.value}",
            )
        return ctx

    return _checker


def require_permission(
    permission: Permission,
) -> Callable[..., Coroutine[Any, Any, TenantContext]]:
    """Dependency enforcing a permission against workspace-scoped TenantContext."""

    async def _checker(
        ctx: TenantContext = Depends(get_tenant_context),
        session: AsyncSession = Depends(get_db),
    ) -> TenantContext:
        if permission not in ctx.effective_permissions:
            await record_audit_event(
                session,
                action="security.permission_denied",
                resource_type="permission",
                resource_id=permission.value,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user.user_id,
                result="denied",
                metadata={
                    "required_permission": permission.value,
                    "org_role": ctx.org_role,
                    "workspace_role": ctx.workspace_role,
                    "workspace_id": str(ctx.workspace_id) if ctx.workspace_id else None,
                },
                correlation_id=ctx.user.correlation_id,
                raw_ip=ctx.user.client_ip,
            )
            await session.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission.value}",
            )
        return ctx

    return _checker
