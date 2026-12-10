"""Transaction-local PostgreSQL RLS context helpers."""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def set_rls_user_context(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Bind authenticated user ID strictly to the current transaction."""
    await session.execute(
        text("SELECT set_config('app.current_user_id', :uid, true)"),
        {"uid": str(user_id)},
    )


async def set_rls_tenant_context(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    workspace_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
) -> None:
    """Bind authoritative organization (and optional workspace/user) context transaction-locally."""
    if user_id is not None:
        await set_rls_user_context(session, user_id)
    await session.execute(
        text("SELECT set_config('app.current_org_id', :oid, true)"),
        {"oid": str(organization_id)},
    )
    await session.execute(
        text("SELECT set_config('app.current_workspace_id', :wid, true)"),
        {"wid": str(workspace_id) if workspace_id is not None else ""},
    )


async def set_rls_invite_token_context(session: AsyncSession, token_hash: str) -> None:
    """Bind scoped invitation token hash strictly for single-use invitation acceptance."""
    await session.execute(
        text("SELECT set_config('app.current_invite_token_hash', :ith, true)"),
        {"ith": token_hash},
    )


async def clear_rls_tenant_context(session: AsyncSession) -> None:
    """Explicitly reset transaction-local RLS context variables."""
    await session.execute(
        text(
            "SELECT "
            "set_config('app.current_org_id', '', true), "
            "set_config('app.current_workspace_id', '', true), "
            "set_config('app.current_user_id', '', true), "
            "set_config('app.current_invite_token_hash', '', true)"
        )
    )
