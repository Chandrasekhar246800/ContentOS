"""Organization endpoints (/api/v1/organizations)."""

from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.core.auth.schemas import OrganizationSummary
from contentos.core.auth.service import load_user_organizations
from contentos.core.models import (
    Organization,
    OrganizationMembership,
    Workspace,
    WorkspaceMembership,
)
from contentos.core.organizations.schemas import (
    CreateOrganizationRequest,
    CreateWorkspaceRequest,
    FinanceAccessCheckResponse,
    OrganizationResponse,
    UpdateOrganizationRequest,
    WorkspaceResponse,
)
from contentos.core.permissions.rbac import Permission
from contentos.infra.rls import set_rls_tenant_context, set_rls_user_context
from contentos.infra.tenant_context import (
    AuthenticatedUser,
    TenantContext,
    get_db,
    require_authenticated_user,
    require_org_permission,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(raw: str) -> str:
    cleaned = _SLUG_RE.sub("-", raw.strip().lower()).strip("-")[:80]
    return cleaned or f"org-{uuid.uuid4().hex[:6]}"


@router.get("", response_model=list[OrganizationSummary])
async def list_organizations(
    user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> list[OrganizationSummary]:
    """List organizations the authenticated user belongs to."""
    return await load_user_organizations(session, user_id=user.user_id)


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: CreateOrganizationRequest,
    user: AuthenticatedUser = Depends(require_authenticated_user),
    session: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    """Create a new organization with owner membership and default workspace atomically."""
    slug = (
        payload.slug.strip().lower()
        if payload.slug
        else f"{_slugify(payload.name)}-{uuid.uuid4().hex[:6]}"
    )

    org_id = uuid.uuid4()
    ws_id = uuid.uuid4()

    await set_rls_user_context(session, user.user_id)
    org = Organization(
        id=org_id,
        name=payload.name.strip(),
        slug=slug,
        owner_user_id=user.user_id,
        default_currency=payload.default_currency.upper(),
        gstin=payload.gstin.strip().upper() if payload.gstin else None,
        status="active",
    )
    session.add(org)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization slug is already in use.",
        ) from exc

    await set_rls_tenant_context(session, organization_id=org.id, user_id=user.user_id)
    session.add(
        OrganizationMembership(
            organization_id=org.id,
            user_id=user.user_id,
            role="org_owner",
            status="active",
            invited_by=None,
        )
    )
    await session.flush()

    ws = Workspace(
        id=ws_id,
        organization_id=org.id,
        name="Main Workspace",
        slug="main",
        timezone="Asia/Kolkata",
        is_default=True,
        status="active",
    )
    session.add(ws)
    await session.flush()

    await set_rls_tenant_context(
        session, organization_id=org.id, workspace_id=ws.id, user_id=user.user_id
    )
    session.add(
        WorkspaceMembership(
            organization_id=org.id,
            workspace_id=ws.id,
            user_id=user.user_id,
            role="creator",
            status="active",
            invited_by=None,
        )
    )
    await record_audit_event(
        session,
        action="organization.created",
        resource_type="organization",
        resource_id=str(org.id),
        organization_id=org.id,
        actor_user_id=user.user_id,
        metadata={"slug": org.slug},
        correlation_id=user.correlation_id,
        raw_ip=user.client_ip,
    )
    await session.flush()
    await session.refresh(org)
    await session.commit()
    return OrganizationResponse.model_validate(org, from_attributes=True)


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get_organization(
    ctx: TenantContext = Depends(require_org_permission(Permission.ORGANIZATION_READ)),
    session: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    org = (
        await session.execute(select(Organization).where(Organization.id == ctx.organization_id))
    ).scalar_one()
    return OrganizationResponse.model_validate(org, from_attributes=True)


@router.patch("/{organization_id}", response_model=OrganizationResponse)
async def update_organization(
    payload: UpdateOrganizationRequest,
    ctx: TenantContext = Depends(require_org_permission(Permission.ORGANIZATION_UPDATE)),
    session: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    org = (
        await session.execute(select(Organization).where(Organization.id == ctx.organization_id))
    ).scalar_one()
    changed: list[str] = []
    if payload.name is not None:
        org.name = payload.name.strip()
        changed.append("name")
    if payload.default_currency is not None:
        org.default_currency = payload.default_currency.upper()
        changed.append("default_currency")
    if payload.gstin is not None:
        org.gstin = payload.gstin.strip().upper() or None
        changed.append("gstin")

    await record_audit_event(
        session,
        action="organization.updated",
        resource_type="organization",
        resource_id=str(org.id),
        organization_id=org.id,
        actor_user_id=ctx.user.user_id,
        metadata={"changed_fields": changed},
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await session.flush()
    await session.refresh(org)
    await session.commit()
    return OrganizationResponse.model_validate(org, from_attributes=True)


@router.get("/{organization_id}/workspaces", response_model=list[WorkspaceResponse])
async def list_organization_workspaces(
    ctx: TenantContext = Depends(require_org_permission(Permission.WORKSPACE_READ)),
    session: AsyncSession = Depends(get_db),
) -> list[WorkspaceResponse]:
    rows = (
        await session.execute(
            select(Workspace)
            .where(
                Workspace.organization_id == ctx.organization_id,
                Workspace.deleted_at.is_(None),
            )
            .order_by(Workspace.is_default.desc(), Workspace.created_at.asc())
        )
    ).scalars().all()

    if ctx.org_role in ("org_owner", "org_admin"):
        return [WorkspaceResponse.model_validate(ws, from_attributes=True) for ws in rows]

    ws_ids = (
        await session.execute(
            select(WorkspaceMembership.workspace_id).where(
                WorkspaceMembership.organization_id == ctx.organization_id,
                WorkspaceMembership.user_id == ctx.user.user_id,
                WorkspaceMembership.status == "active",
            )
        )
    ).scalars().all()
    allowed = set(ws_ids)
    return [
        WorkspaceResponse.model_validate(ws, from_attributes=True)
        for ws in rows
        if ws.id in allowed
    ]


@router.post(
    "/{organization_id}/workspaces",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace(
    payload: CreateWorkspaceRequest,
    ctx: TenantContext = Depends(require_org_permission(Permission.WORKSPACE_CREATE)),
    session: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    slug = (
        payload.slug.strip().lower()
        if payload.slug
        else f"{_slugify(payload.name)}-{uuid.uuid4().hex[:4]}"
    )
    ws = Workspace(
        organization_id=ctx.organization_id,
        name=payload.name.strip(),
        slug=slug,
        timezone=payload.timezone.strip(),
        is_default=False,
        status="active",
    )
    session.add(ws)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Workspace slug already exists in this organization.",
        ) from exc

    session.add(
        WorkspaceMembership(
            organization_id=ctx.organization_id,
            workspace_id=ws.id,
            user_id=ctx.user.user_id,
            role="manager",
            status="active",
            invited_by=ctx.user.user_id,
        )
    )
    await record_audit_event(
        session,
        action="workspace.created",
        resource_type="workspace",
        resource_id=str(ws.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={"slug": ws.slug},
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await session.flush()
    await session.refresh(ws)
    await session.commit()
    return WorkspaceResponse.model_validate(ws, from_attributes=True)


@router.get(
    "/{organization_id}/finance-access-check",
    response_model=FinanceAccessCheckResponse,
)
async def check_finance_access(
    ctx: TenantContext = Depends(require_org_permission(Permission.FINANCE_READ)),
) -> FinanceAccessCheckResponse:
    """Verify finance:read RBAC enforcement (no Revenue OS logic)."""
    return FinanceAccessCheckResponse(
        organization_id=ctx.organization_id,
        finance_access=True,
        org_role=ctx.org_role,
        workspace_role=ctx.workspace_role,
    )
