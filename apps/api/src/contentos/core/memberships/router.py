"""Organization and workspace team membership endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.core.auth.schemas import MessageResponse
from contentos.core.memberships.schemas import (
    OrganizationMemberResponse,
    UpdateMemberRoleRequest,
    WorkspaceMemberRoleResponse,
)
from contentos.core.models import (
    Organization,
    OrganizationMembership,
    User,
    Workspace,
    WorkspaceMembership,
)
from contentos.core.permissions.rbac import (
    Permission,
    can_assign_org_role,
    can_modify_target_member,
)
from contentos.infra.tenant_context import TenantContext, get_db, require_org_permission

router = APIRouter(prefix="/organizations/{organization_id}/members", tags=["memberships"])


async def _count_active_owners(session: AsyncSession, organization_id: uuid.UUID) -> int:
    count = (
        await session.execute(
            select(func.count())
            .select_from(OrganizationMembership)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.role == "org_owner",
                OrganizationMembership.status == "active",
            )
        )
    ).scalar_one()
    return int(count)


@router.get("", response_model=list[OrganizationMemberResponse])
async def list_organization_members(
    ctx: TenantContext = Depends(require_org_permission(Permission.TEAM_READ)),
    session: AsyncSession = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    org_rows = (
        await session.execute(
            select(OrganizationMembership, User)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.status != "revoked",
                User.deleted_at.is_(None),
            )
            .order_by(OrganizationMembership.joined_at.asc())
        )
    ).all()

    ws_rows = (
        await session.execute(
            select(WorkspaceMembership, Workspace.name)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .where(
                WorkspaceMembership.organization_id == ctx.organization_id,
                WorkspaceMembership.status != "revoked",
            )
        )
    ).all()

    ws_by_user: dict[uuid.UUID, list[WorkspaceMemberRoleResponse]] = {}
    for wm, ws_name in ws_rows:
        ws_by_user.setdefault(wm.user_id, []).append(
            WorkspaceMemberRoleResponse(
                workspace_id=wm.workspace_id,
                workspace_name=ws_name,
                role=wm.role,
                status=wm.status,
            )
        )

    return [
        OrganizationMemberResponse(
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            org_role=org_mem.role,
            status=org_mem.status,
            joined_at=org_mem.joined_at,
            workspaces=ws_by_user.get(user.id, []),
        )
        for org_mem, user in org_rows
    ]


@router.patch("/{target_user_id}", response_model=OrganizationMemberResponse)
async def update_member_role(
    target_user_id: uuid.UUID,
    payload: UpdateMemberRoleRequest,
    ctx: TenantContext = Depends(require_org_permission(Permission.TEAM_MANAGE_ROLES)),
    session: AsyncSession = Depends(get_db),
) -> OrganizationMemberResponse:
    if target_user_id == ctx.user.user_id and payload.org_role is not None:
        await record_audit_event(
            session,
            action="security.self_role_modification_blocked",
            resource_type="organization_membership",
            resource_id=str(target_user_id),
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.user_id,
            result="denied",
            metadata={"requested_role": payload.org_role},
            correlation_id=ctx.user.correlation_id,
            raw_ip=ctx.user.client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Users cannot modify their own organization role.",
        )

    row = (
        await session.execute(
            select(OrganizationMembership, User)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.user_id == target_user_id,
                OrganizationMembership.status != "revoked",
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization member not found.",
        )

    org_mem: OrganizationMembership = row[0]
    target_user: User = row[1]

    if not can_modify_target_member(
        actor_org_role=ctx.org_role, target_current_org_role=org_mem.role
    ):
        await record_audit_event(
            session,
            action="security.privilege_escalation_attempt",
            resource_type="organization_membership",
            resource_id=str(target_user_id),
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.user_id,
            result="denied",
            metadata={"target_role": org_mem.role, "actor_role": ctx.org_role},
            correlation_id=ctx.user.correlation_id,
            raw_ip=ctx.user.client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient authority to modify this member.",
        )

    before_role = org_mem.role
    before_status = org_mem.status

    if payload.org_role is not None:
        if not can_assign_org_role(actor_org_role=ctx.org_role, target_org_role=payload.org_role):
            await record_audit_event(
                session,
                action="security.privilege_escalation_attempt",
                resource_type="organization_membership",
                resource_id=str(target_user_id),
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user.user_id,
                result="denied",
                metadata={"requested_role": payload.org_role, "actor_role": ctx.org_role},
                correlation_id=ctx.user.correlation_id,
                raw_ip=ctx.user.client_ip,
            )
            await session.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot assign a role above your authority.",
            )
        if (
            org_mem.role == "org_owner"
            and payload.org_role != "org_owner"
            and await _count_active_owners(session, ctx.organization_id) <= 1
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot demote the last active organization owner.",
            )
        org_mem.role = payload.org_role
        if payload.org_role == "org_owner":
            org = (
                await session.execute(
                    select(Organization).where(Organization.id == ctx.organization_id)
                )
            ).scalar_one()
            org.owner_user_id = target_user_id

    if payload.status is not None:
        if (
            org_mem.role == "org_owner"
            and payload.status != "active"
            and await _count_active_owners(session, ctx.organization_id) <= 1
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot suspend the last active organization owner.",
            )
        org_mem.status = payload.status

    for assign in payload.workspace_assignments:
        ws = (
            await session.execute(
                select(Workspace).where(
                    Workspace.id == assign.workspace_id,
                    Workspace.organization_id == ctx.organization_id,
                    Workspace.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if ws is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Workspace {assign.workspace_id} does not belong to this organization.",
            )
        existing_wm = (
            await session.execute(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == assign.workspace_id,
                    WorkspaceMembership.user_id == target_user_id,
                )
            )
        ).scalar_one_or_none()
        if existing_wm is None:
            session.add(
                WorkspaceMembership(
                    organization_id=ctx.organization_id,
                    workspace_id=assign.workspace_id,
                    user_id=target_user_id,
                    role=assign.role,
                    status="active",
                    invited_by=ctx.user.user_id,
                )
            )
        else:
            existing_wm.role = assign.role
            existing_wm.status = "active"

    await record_audit_event(
        session,
        action="membership.role_changed",
        resource_type="organization_membership",
        resource_id=str(org_mem.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={
            "target_user_id": str(target_user_id),
            "before": {"org_role": before_role, "status": before_status},
            "after": {"org_role": org_mem.role, "status": org_mem.status},
        },
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await session.commit()

    ws_rows = (
        await session.execute(
            select(WorkspaceMembership, Workspace.name)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .where(
                WorkspaceMembership.organization_id == ctx.organization_id,
                WorkspaceMembership.user_id == target_user_id,
                WorkspaceMembership.status != "revoked",
            )
        )
    ).all()
    return OrganizationMemberResponse(
        user_id=target_user.id,
        full_name=target_user.full_name,
        email=target_user.email,
        org_role=org_mem.role,
        status=org_mem.status,
        joined_at=org_mem.joined_at,
        workspaces=[
            WorkspaceMemberRoleResponse(
                workspace_id=wm.workspace_id,
                workspace_name=ws_name,
                role=wm.role,
                status=wm.status,
            )
            for wm, ws_name in ws_rows
        ],
    )


@router.delete("/{target_user_id}", response_model=MessageResponse)
async def revoke_member(
    target_user_id: uuid.UUID,
    ctx: TenantContext = Depends(require_org_permission(Permission.TEAM_REVOKE)),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    org_mem = (
        await session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.user_id == target_user_id,
                OrganizationMembership.status != "revoked",
            )
        )
    ).scalar_one_or_none()
    if org_mem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization member not found.",
        )

    if not can_modify_target_member(
        actor_org_role=ctx.org_role, target_current_org_role=org_mem.role
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient authority to remove this member.",
        )

    if (
        org_mem.role == "org_owner"
        and await _count_active_owners(session, ctx.organization_id) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot remove the last active organization owner.",
        )

    org_mem.status = "revoked"
    wm_rows = (
        await session.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.organization_id == ctx.organization_id,
                WorkspaceMembership.user_id == target_user_id,
            )
        )
    ).scalars().all()
    for wm in wm_rows:
        wm.status = "revoked"

    await record_audit_event(
        session,
        action="membership.revoked",
        resource_type="organization_membership",
        resource_id=str(org_mem.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={"target_user_id": str(target_user_id), "previous_role": org_mem.role},
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await session.commit()
    return MessageResponse(message="Member access revoked.")
