"""Organization and workspace team invitation endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.core.auth.schemas import MessageResponse
from contentos.core.invitations.schemas import (
    AcceptInvitationRequest,
    AcceptInvitationResponse,
    CreateInvitationRequest,
    InvitationResponse,
)
from contentos.core.memberships.schemas import WorkspaceAssignmentInput
from contentos.core.models import (
    Invitation,
    OrganizationMembership,
    User,
    Workspace,
    WorkspaceMembership,
)
from contentos.core.permissions.rbac import Permission, can_assign_org_role
from contentos.infra.email import EmailSender
from contentos.infra.rls import set_rls_invite_token_context, set_rls_tenant_context
from contentos.infra.security import generate_opaque_token, hash_token, normalize_email
from contentos.infra.tenant_context import (
    AuthenticatedUser,
    TenantContext,
    get_app_settings,
    get_db,
    require_authenticated_user,
    require_org_permission,
)

router = APIRouter(tags=["invitations"])


def _to_invitation_response(inv: Invitation) -> InvitationResponse:
    assignments = [
        WorkspaceAssignmentInput(
            workspace_id=uuid.UUID(str(item["workspace_id"])),
            role=item["role"],
        )
        for item in inv.workspace_assignments
    ]
    return InvitationResponse(
        id=inv.id,
        organization_id=inv.organization_id,
        email=inv.email,
        organization_role=inv.organization_role,
        workspace_assignments=assignments,
        status=inv.status,
        expires_at=inv.expires_at,
        created_at=inv.created_at,
    )


@router.get(
    "/organizations/{organization_id}/invitations",
    response_model=list[InvitationResponse],
)
async def list_invitations(
    ctx: TenantContext = Depends(require_org_permission(Permission.TEAM_READ)),
    session: AsyncSession = Depends(get_db),
) -> list[InvitationResponse]:
    rows = (
        await session.execute(
            select(Invitation)
            .where(Invitation.organization_id == ctx.organization_id)
            .order_by(desc(Invitation.created_at))
        )
    ).scalars().all()
    return [_to_invitation_response(item) for item in rows]


@router.post(
    "/organizations/{organization_id}/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_invitation(
    payload: CreateInvitationRequest,
    request: Request,
    ctx: TenantContext = Depends(require_org_permission(Permission.TEAM_INVITE)),
    session: AsyncSession = Depends(get_db),
) -> InvitationResponse:
    settings = get_app_settings(request)
    email_sender: EmailSender = request.app.state.email_sender
    target_email = normalize_email(payload.email)

    if not can_assign_org_role(
        actor_org_role=ctx.org_role, target_org_role=payload.organization_role
    ):
        await record_audit_event(
            session,
            action="security.privilege_escalation_attempt",
            resource_type="invitation",
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.user_id,
            result="denied",
            metadata={"requested_org_role": payload.organization_role},
            correlation_id=ctx.user.correlation_id,
            raw_ip=ctx.user.client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient authority to invite with this role.",
        )

    # Reject if target email is already an active member of this organization
    existing_member = (
        await session.execute(
            select(OrganizationMembership.id)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.status == "active",
                User.email == target_email,
                User.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing_member is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already an active member of this organization.",
        )

    # Validate every assigned workspace belongs to this organization
    requested_ws_ids = [item.workspace_id for item in payload.workspace_assignments]
    valid_ws_rows = (
        await session.execute(
            select(Workspace.id).where(
                Workspace.organization_id == ctx.organization_id,
                Workspace.id.in_(requested_ws_ids),
                Workspace.deleted_at.is_(None),
                Workspace.status == "active",
            )
        )
    ).scalars().all()
    if len(set(valid_ws_rows)) != len(set(requested_ws_ids)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more workspaces do not belong to this organization.",
        )

    # Reject duplicate pending invitation
    dup = (
        await session.execute(
            select(Invitation.id).where(
                Invitation.organization_id == ctx.organization_id,
                Invitation.email == target_email,
                Invitation.status == "pending",
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active pending invitation already exists for this email.",
        )

    raw_token = generate_opaque_token()
    now = datetime.now(UTC)
    inv = Invitation(
        organization_id=ctx.organization_id,
        email=target_email,
        organization_role=payload.organization_role,
        workspace_assignments=[
            {"workspace_id": str(item.workspace_id), "role": item.role}
            for item in payload.workspace_assignments
        ],
        token_hash=hash_token(raw_token),
        status="pending",
        invited_by=ctx.user.user_id,
        expires_at=now + timedelta(days=settings.INVITATION_EXPIRE_DAYS),
    )
    session.add(inv)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active pending invitation already exists for this email.",
        ) from exc

    await record_audit_event(
        session,
        action="invitation.created",
        resource_type="invitation",
        resource_id=str(inv.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={
            "email": target_email,
            "organization_role": payload.organization_role,
        },
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await session.flush()
    await session.refresh(inv)
    await session.commit()

    accept_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/invitations/accept?token={raw_token}"
    await email_sender.send(
        to_email=target_email,
        subject="You have been invited to a ContentOS organization",
        template_name="team_invitation",
        token=raw_token,
        action_url=accept_url,
    )
    return _to_invitation_response(inv)


@router.post("/invitations/accept", response_model=AcceptInvitationResponse)
async def accept_invitation(
    payload: AcceptInvitationRequest,
    auth_user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> AcceptInvitationResponse:
    """Accept an invitation strictly matching the authenticated user's verified email."""
    token_digest = hash_token(payload.token)
    await set_rls_invite_token_context(session, token_digest)

    inv = (
        await session.execute(
            select(Invitation).where(Invitation.token_hash == token_digest).with_for_update()
        )
    ).scalar_one_or_none()
    if inv is None or inv.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation is invalid or no longer pending.",
        )

    now = datetime.now(UTC)
    if inv.expires_at <= now:
        inv.status = "expired"
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation has expired.",
        )

    if normalize_email(auth_user.email) != normalize_email(inv.email):
        await record_audit_event(
            session,
            action="security.invitation_email_mismatch",
            resource_type="invitation",
            resource_id=str(inv.id),
            organization_id=None,
            actor_user_id=auth_user.user_id,
            result="denied",
            correlation_id=auth_user.correlation_id,
            raw_ip=auth_user.client_ip,
        )
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This invitation was issued for a different email address.",
        )

    await set_rls_tenant_context(
        session, organization_id=inv.organization_id, user_id=auth_user.user_id
    )

    org_mem = (
        await session.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == inv.organization_id,
                OrganizationMembership.user_id == auth_user.user_id,
            )
        )
    ).scalar_one_or_none()
    if org_mem is None:
        org_mem = OrganizationMembership(
            organization_id=inv.organization_id,
            user_id=auth_user.user_id,
            role=inv.organization_role,
            status="active",
            invited_by=inv.invited_by,
        )
        session.add(org_mem)
    else:
        org_mem.role = inv.organization_role
        org_mem.status = "active"
    await session.flush()

    assigned_ws_ids: list[uuid.UUID] = []
    for item in inv.workspace_assignments:
        ws_id = uuid.UUID(str(item["workspace_id"]))
        ws_role = str(item["role"])
        assigned_ws_ids.append(ws_id)
        existing_wm = (
            await session.execute(
                select(WorkspaceMembership).where(
                    WorkspaceMembership.workspace_id == ws_id,
                    WorkspaceMembership.user_id == auth_user.user_id,
                )
            )
        ).scalar_one_or_none()
        if existing_wm is None:
            session.add(
                WorkspaceMembership(
                    organization_id=inv.organization_id,
                    workspace_id=ws_id,
                    user_id=auth_user.user_id,
                    role=ws_role,
                    status="active",
                    invited_by=inv.invited_by,
                )
            )
        else:
            existing_wm.role = ws_role
            existing_wm.status = "active"

    inv.status = "accepted"
    inv.accepted_by_user_id = auth_user.user_id
    inv.accepted_at = now

    await record_audit_event(
        session,
        action="invitation.accepted",
        resource_type="invitation",
        resource_id=str(inv.id),
        organization_id=inv.organization_id,
        actor_user_id=auth_user.user_id,
        metadata={
            "organization_role": inv.organization_role,
            "workspace_ids": [str(w) for w in assigned_ws_ids],
        },
        correlation_id=auth_user.correlation_id,
        raw_ip=auth_user.client_ip,
    )
    await record_audit_event(
        session,
        action="membership.created",
        resource_type="organization_membership",
        resource_id=str(org_mem.id),
        organization_id=inv.organization_id,
        actor_user_id=auth_user.user_id,
        metadata={"organization_role": inv.organization_role},
        correlation_id=auth_user.correlation_id,
        raw_ip=auth_user.client_ip,
    )
    await session.commit()

    return AcceptInvitationResponse(
        message="Invitation accepted.",
        organization_id=inv.organization_id,
        organization_role=inv.organization_role,
        workspace_ids=assigned_ws_ids,
    )


@router.post(
    "/organizations/{organization_id}/invitations/{invitation_id}/resend",
    response_model=InvitationResponse,
)
async def resend_invitation(
    invitation_id: uuid.UUID,
    request: Request,
    ctx: TenantContext = Depends(require_org_permission(Permission.TEAM_INVITE)),
    session: AsyncSession = Depends(get_db),
) -> InvitationResponse:
    settings = get_app_settings(request)
    email_sender: EmailSender = request.app.state.email_sender

    inv = (
        await session.execute(
            select(Invitation).where(
                Invitation.id == invitation_id,
                Invitation.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if inv is None or inv.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pending invitation not found.",
        )

    raw_token = generate_opaque_token()
    inv.token_hash = hash_token(raw_token)
    inv.expires_at = datetime.now(UTC) + timedelta(days=settings.INVITATION_EXPIRE_DAYS)

    await record_audit_event(
        session,
        action="invitation.resent",
        resource_type="invitation",
        resource_id=str(inv.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await session.flush()
    await session.refresh(inv)
    await session.commit()

    accept_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/invitations/accept?token={raw_token}"
    await email_sender.send(
        to_email=inv.email,
        subject="Reminder: You have been invited to ContentOS",
        template_name="team_invitation",
        token=raw_token,
        action_url=accept_url,
    )
    return _to_invitation_response(inv)


@router.delete(
    "/organizations/{organization_id}/invitations/{invitation_id}",
    response_model=MessageResponse,
)
async def revoke_invitation(
    invitation_id: uuid.UUID,
    ctx: TenantContext = Depends(require_org_permission(Permission.TEAM_INVITE)),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    inv = (
        await session.execute(
            select(Invitation).where(
                Invitation.id == invitation_id,
                Invitation.organization_id == ctx.organization_id,
                Invitation.status == "pending",
            )
        )
    ).scalar_one_or_none()
    if inv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pending invitation not found.",
        )

    inv.status = "revoked"
    inv.revoked_at = datetime.now(UTC)
    await record_audit_event(
        session,
        action="invitation.revoked",
        resource_type="invitation",
        resource_id=str(inv.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await session.commit()
    return MessageResponse(message="Invitation revoked.")
