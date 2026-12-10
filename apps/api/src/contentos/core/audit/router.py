"""Organization-scoped append-only audit log endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.models import AuditLog, User
from contentos.core.permissions.rbac import Permission
from contentos.infra.tenant_context import TenantContext, get_db, require_org_permission

router = APIRouter(prefix="/organizations/{organization_id}/audit-logs", tags=["audit"])


class AuditLogItemResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    actor_email: str | None
    action: str
    resource_type: str
    resource_id: str | None
    result: str
    metadata: dict[str, Any]
    correlation_id: str | None
    ip_masked: str | None
    created_at: datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditLogItemResponse]
    total: int
    limit: int
    offset: int


@router.get("", response_model=AuditLogListResponse)
async def list_organization_audit_logs(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    action_prefix: str | None = Query(default=None, max_length=64),
    ctx: TenantContext = Depends(require_org_permission(Permission.AUDIT_READ)),
    session: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    """List append-only audit logs for the verified organization (RLS-enforced)."""
    base_filter = [AuditLog.organization_id == ctx.organization_id]
    if action_prefix:
        base_filter.append(AuditLog.action.startswith(action_prefix.strip()))

    total = int(
        (
            await session.execute(select(func.count()).select_from(AuditLog).where(*base_filter))
        ).scalar_one()
    )

    stmt = (
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(*base_filter)
        .order_by(desc(AuditLog.created_at))
        .limit(limit)
        .offset(offset)
    )
    rows = (await session.execute(stmt)).all()
    items = [
        AuditLogItemResponse(
            id=row[0].id,
            organization_id=row[0].organization_id,
            actor_user_id=row[0].actor_user_id,
            actor_email=row[1],
            action=row[0].action,
            resource_type=row[0].resource_type,
            resource_id=row[0].resource_id,
            result=row[0].result,
            metadata=row[0].metadata_json,
            correlation_id=row[0].correlation_id,
            ip_masked=row[0].ip_masked,
            created_at=row[0].created_at,
        )
        for row in rows
    ]
    return AuditLogListResponse(items=items, total=total, limit=limit, offset=offset)
