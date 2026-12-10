"""Append-only audit logging service with metadata redaction and IP masking."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.models import AuditLog
from contentos.infra.logging import redact_value
from contentos.infra.security import mask_ip


async def record_audit_event(
    session: AsyncSession,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    organization_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    result: str = "success",
    metadata: dict[str, Any] | None = None,
    correlation_id: str | None = None,
    raw_ip: str | None = None,
) -> None:
    """Persist an immutable, redacted audit log record within the current transaction."""
    safe_metadata: dict[str, Any] = {}
    if metadata:
        redacted = redact_value("metadata", metadata)
        if isinstance(redacted, dict):
            safe_metadata = redacted

    await session.execute(
        insert(AuditLog).values(
            id=uuid.uuid4(),
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            result=result,
            metadata_json=safe_metadata,
            correlation_id=correlation_id,
            ip_masked=mask_ip(raw_ip),
            created_at=datetime.now(UTC),
        )
    )
