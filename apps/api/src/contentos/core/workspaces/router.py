"""Workspace endpoints (/api/v1/workspaces)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.core.models import (
    Organization,
    OrganizationMembership,
    Workspace,
    WorkspaceMembership,
)
from contentos.core.organizations.schemas import OrganizationResponse, WorkspaceResponse
from contentos.core.permissions.rbac import Permission
from contentos.core.workspaces.schemas import SelectWorkspaceResponse, UpdateWorkspaceRequest
from contentos.infra.tenant_context import (
    AuthenticatedUser,
    TenantContext,
    get_db,
    require_authenticated_user,
    resolve_organization_context,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


async def _resolve_workspace_context_by_path(
    workspace_id: uuid.UUID,
    user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> TenantContext:
    stmt = (
        select(Workspace)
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
        )
    )
    ws = (await session.execute(stmt)).scalar_one_or_none()
    if ws is None:
        await record_audit_event(
            session,
            action="security.cross_tenant_workspace_access",
            resource_type="workspace",
            resource_id=str(workspace_id),
            actor_user_id=user.user_id,
            result="denied",
            correlation_id=user.correlation_id,
            raw_ip=user.client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace access denied.",
        )

    return await resolve_organization_context(
        organization_id=ws.organization_id,
        user=user,
        session=session,
        workspace_id=ws.id,
    )


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    ctx: TenantContext = Depends(_resolve_workspace_context_by_path),
    session: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    if Permission.WORKSPACE_READ not in ctx.effective_permissions:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")
    ws = (
        await session.execute(select(Workspace).where(Workspace.id == ctx.workspace_id))
    ).scalar_one()
    return WorkspaceResponse.model_validate(ws, from_attributes=True)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    payload: UpdateWorkspaceRequest,
    ctx: TenantContext = Depends(_resolve_workspace_context_by_path),
    session: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    if Permission.WORKSPACE_UPDATE not in ctx.effective_permissions:
        await record_audit_event(
            session,
            action="security.permission_denied",
            resource_type="workspace",
            resource_id=str(ctx.workspace_id),
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.user_id,
            result="denied",
            metadata={"required_permission": Permission.WORKSPACE_UPDATE.value},
            correlation_id=ctx.user.correlation_id,
            raw_ip=ctx.user.client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing workspace:update permission.",
        )

    ws = (
        await session.execute(select(Workspace).where(Workspace.id == ctx.workspace_id))
    ).scalar_one()
    changed: list[str] = []
    if payload.name is not None:
        ws.name = payload.name.strip()
        changed.append("name")
    if payload.timezone is not None:
        ws.timezone = payload.timezone.strip()
        changed.append("timezone")
    if payload.status is not None:
        if ws.is_default and payload.status == "archived":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Default workspace cannot be archived.",
            )
        ws.status = payload.status
        changed.append("status")

    await record_audit_event(
        session,
        action="workspace.updated",
        resource_type="workspace",
        resource_id=str(ws.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={"changed_fields": changed},
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await session.flush()
    await session.refresh(ws)
    await session.commit()
    return WorkspaceResponse.model_validate(ws, from_attributes=True)


@router.post("/{workspace_id}/select", response_model=SelectWorkspaceResponse)
async def select_workspace(
    ctx: TenantContext = Depends(_resolve_workspace_context_by_path),
    session: AsyncSession = Depends(get_db),
) -> SelectWorkspaceResponse:
    """Backend-verified workspace switching returning authoritative org, roles, and permissions."""
    org = (
        await session.execute(select(Organization).where(Organization.id == ctx.organization_id))
    ).scalar_one()
    ws = (
        await session.execute(select(Workspace).where(Workspace.id == ctx.workspace_id))
    ).scalar_one()
    return SelectWorkspaceResponse(
        organization=OrganizationResponse.model_validate(org, from_attributes=True),
        workspace=WorkspaceResponse.model_validate(ws, from_attributes=True),
        org_role=ctx.org_role,
        workspace_role=ctx.workspace_role,
        effective_permissions=sorted(p.value for p in ctx.effective_permissions),
    )
