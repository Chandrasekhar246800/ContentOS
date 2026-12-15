"""PostgreSQL Row-Level Security (RLS) and constrained connection-pooling isolation tests.

All tenant data assertions execute strictly via the runtime application role (`contentos_app`)
configured with NOSUPERUSER and NOBYPASSRLS, using pool_size=2 and max_overflow=0 for pooling tests.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from contentos.core.models import (
    AuditLog,
    Invitation,
    Organization,
    OrganizationMembership,
    User,
    Workspace,
    WorkspaceMembership,
)
from contentos.infra.db import build_session_factory
from contentos.infra.rls import (
    clear_rls_tenant_context,
    set_rls_tenant_context,
    set_rls_user_context,
)
from contentos.infra.security import hash_password, hash_token

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_DB_INTEGRATION_TESTS"),
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with live Postgres to run RLS & pooling tests.",
)

TENANT_TABLES = (
    "organizations",
    "workspaces",
    "organization_memberships",
    "workspace_memberships",
    "invitations",
    "audit_logs",
)


def _app_db_url() -> str:
    url = os.environ["DATABASE_URL"]
    assert "contentos_app" in url, "RLS tests must run as non-privileged contentos_app role"
    return url


@pytest.fixture
async def constrained_pool_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        _app_db_url(),
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=0,
    )
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_postgres_role_privileges_and_forced_rls_flags(
    constrained_pool_engine: AsyncEngine,
) -> None:
    async with constrained_pool_engine.connect() as conn:
        role_row = (
            await conn.execute(
                text(
                    "SELECT current_user, rolsuper, rolbypassrls, rolcreatedb, rolcreaterole "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
        ).first()
        assert role_row is not None
        assert role_row[0] == "contentos_app"
        assert role_row[1] is False  # NOSUPERUSER
        assert role_row[2] is False  # NOBYPASSRLS
        assert role_row[3] is False
        assert role_row[4] is False

        for table in TENANT_TABLES:
            tbl = (
                await conn.execute(
                    text(
                        "SELECT relrowsecurity, relforcerowsecurity, pg_get_userbyid(relowner) "
                        "FROM pg_class WHERE relname = :tbl AND relkind = 'r'"
                    ),
                    {"tbl": table},
                )
            ).first()
            assert tbl is not None, f"Missing table {table}"
            assert tbl[0] is True, f"{table} missing ENABLE ROW LEVEL SECURITY"
            assert tbl[1] is True, f"{table} missing FORCE ROW LEVEL SECURITY"
            assert tbl[2] != "contentos_app", f"{table} must not be owned by contentos_app"


@pytest.mark.asyncio
async def test_rls_fail_closed_cross_tenant_isolation_and_append_only_audit_logs(
    constrained_pool_engine: AsyncEngine,
) -> None:
    factory = build_session_factory(constrained_pool_engine)
    suffix = uuid.uuid4().hex[:8]

    async def _seed_tenant(label: str) -> dict[str, uuid.UUID]:
        uid = uuid.uuid4()
        org_id = uuid.uuid4()
        ws_id = uuid.uuid4()
        async with factory() as session:
            user = User(
                id=uid,
                email=f"rls-{label}-{suffix}@example.com",
                password_hash=hash_password("TenantSecret!2026"),
                full_name=f"User {label}",
                is_verified=True,
                is_active=True,
            )
            session.add(user)
            await session.flush()

            await set_rls_user_context(session, uid)
            org = Organization(
                id=org_id,
                name=f"Org {label} {suffix}",
                slug=f"org-{label}-{suffix}",
                owner_user_id=uid,
                default_currency="INR",
                status="active",
            )
            session.add(org)
            await session.flush()

            await set_rls_tenant_context(session, organization_id=org_id, user_id=uid)
            session.add(
                OrganizationMembership(
                    organization_id=org_id,
                    user_id=uid,
                    role="org_owner",
                    status="active",
                    invited_by=uid,
                )
            )
            await session.flush()
            session.add(
                Workspace(
                    id=ws_id,
                    organization_id=org_id,
                    name=f"WS {label}",
                    slug=f"ws-{label}",
                    timezone="UTC",
                    is_default=True,
                    status="active",
                )
            )
            await session.flush()
            session.add(
                WorkspaceMembership(
                    organization_id=org_id,
                    workspace_id=ws_id,
                    user_id=uid,
                    role="creator",
                    status="active",
                    invited_by=uid,
                )
            )
            session.add(
                Invitation(
                    organization_id=org_id,
                    email=f"inv-{label}-{suffix}@example.com",
                    organization_role="member",
                    workspace_assignments=[{"workspace_id": str(ws_id), "role": "viewer"}],
                    token_hash=hash_token(f"token-{label}-{suffix}"),
                    expires_at=(
                        await session.execute(text("SELECT now() + interval '1 day'"))
                    ).scalar_one(),
                    status="pending",
                    invited_by=uid,
                )
            )
            session.add(
                AuditLog(
                    organization_id=org_id,
                    actor_user_id=uid,
                    action=f"rls.probe.{label}",
                    resource_type="organization",
                    resource_id=str(org_id),
                    result="success",
                )
            )
            await session.commit()
        return {"user_id": uid, "org_id": org_id, "ws_id": ws_id}

    tenant_a = await _seed_tenant("a")
    tenant_b = await _seed_tenant("b")

    # 1. Fail-closed: unset tenant context returns 0 rows on ALL 6 tenant tables
    async with factory() as session:
        await clear_rls_tenant_context(session)
        for model in (
            Organization,
            Workspace,
            OrganizationMembership,
            WorkspaceMembership,
            Invitation,
            AuditLog,
        ):
            count = (await session.execute(select(func.count()).select_from(model))).scalar_one()
            assert count == 0, f"Unset RLS context returned {count} rows from {model.__tablename__}"

    # 2. Tenant A sees ONLY Tenant A rows across all 6 tables (never Tenant B)
    async with factory() as session:
        await set_rls_tenant_context(
            session,
            organization_id=tenant_a["org_id"],
            workspace_id=tenant_a["ws_id"],
            user_id=tenant_a["user_id"],
        )
        org_ids = (await session.execute(text("SELECT id FROM organizations"))).scalars().all()
        assert org_ids == [tenant_a["org_id"]]

        ws_orgs = (
            (await session.execute(text("SELECT organization_id FROM workspaces"))).scalars().all()
        )
        assert ws_orgs == [tenant_a["org_id"]]

        om_orgs = (
            (await session.execute(text("SELECT organization_id FROM organization_memberships")))
            .scalars()
            .all()
        )
        assert om_orgs == [tenant_a["org_id"]]

        wm_orgs = (
            (await session.execute(text("SELECT organization_id FROM workspace_memberships")))
            .scalars()
            .all()
        )
        assert wm_orgs == [tenant_a["org_id"]]

        inv_orgs = (
            (await session.execute(text("SELECT organization_id FROM invitations"))).scalars().all()
        )
        assert inv_orgs == [tenant_a["org_id"]]

        audit_orgs = (
            (await session.execute(text("SELECT organization_id FROM audit_logs"))).scalars().all()
        )
        assert audit_orgs == [tenant_a["org_id"]]

        # Cross-tenant UPDATE affects 0 rows
        upd = await session.execute(
            text("UPDATE organizations SET name = 'Pwned' WHERE id = :b_org"),
            {"b_org": tenant_b["org_id"]},
        )
        assert upd.rowcount == 0

        # Cross-tenant INSERT fails RLS WITH CHECK
        with pytest.raises(ProgrammingError):
            await session.execute(
                text(
                    "INSERT INTO workspaces "
                    "(id, organization_id, name, slug, timezone, is_default, status) "
                    "VALUES (:id, :b_org, 'Injected', 'injected', 'UTC', false, 'active')"
                ),
                {"id": uuid.uuid4(), "b_org": tenant_b["org_id"]},
            )
        await session.rollback()

    # 3. Append-only audit_logs: UPDATE & DELETE must be denied for contentos_app
    async with factory() as session:
        await set_rls_tenant_context(
            session, organization_id=tenant_a["org_id"], user_id=tenant_a["user_id"]
        )
        with pytest.raises(ProgrammingError):
            await session.execute(
                text("UPDATE audit_logs SET result = 'tampered' WHERE organization_id = :org_id"),
                {"org_id": tenant_a["org_id"]},
            )
        await session.rollback()

        await set_rls_tenant_context(
            session, organization_id=tenant_a["org_id"], user_id=tenant_a["user_id"]
        )
        with pytest.raises(ProgrammingError):
            await session.execute(
                text("DELETE FROM audit_logs WHERE organization_id = :org_id"),
                {"org_id": tenant_a["org_id"]},
            )
        await session.rollback()

    # 4. Constrained pool interleaving (pool_size=2, max_overflow=0):
    # Verify NO transaction-local context survives COMMIT, ROLLBACK, or pooled connection reuse.
    async def _probe_session(
        org_id: uuid.UUID | None, *, force_rollback: bool = False
    ) -> list[uuid.UUID]:
        async with factory() as session:
            if org_id is not None:
                await set_rls_tenant_context(session, organization_id=org_id)
            ids = list(
                (await session.execute(text("SELECT id FROM organizations"))).scalars().all()
            )
            if force_rollback:
                await session.rollback()
            else:
                await session.commit()
            return ids

    assert await _probe_session(tenant_a["org_id"]) == [tenant_a["org_id"]]
    # Same pooled connection reused immediately WITHOUT setting context -> MUST return 0 rows!
    assert await _probe_session(None) == []
    # Tenant B runs and rolls back -> next unset check returns 0 rows, Tenant A stays isolated
    assert await _probe_session(tenant_b["org_id"], force_rollback=True) == [tenant_b["org_id"]]
    assert await _probe_session(None) == []
    assert await _probe_session(tenant_a["org_id"], force_rollback=True) == [tenant_a["org_id"]]
    assert await _probe_session(None) == []
    assert await _probe_session(tenant_b["org_id"]) == [tenant_b["org_id"]]
    assert await _probe_session(tenant_a["org_id"]) == [tenant_a["org_id"]]

    # Verify raw GUCs are blank on fresh pooled checkout
    async with constrained_pool_engine.connect() as conn:
        guc_org = (
            await conn.execute(text("SELECT current_setting('app.current_org_id', true)"))
        ).scalar_one()
        guc_user = (
            await conn.execute(text("SELECT current_setting('app.current_user_id', true)"))
        ).scalar_one()
        assert guc_org in (None, "")
        assert guc_user in (None, "")


@pytest.mark.asyncio
async def test_rls_complete_dml_matrix_across_all_six_tenant_tables_and_grants(
    constrained_pool_engine: AsyncEngine,
) -> None:
    """Verify SELECT, INSERT, UPDATE, and DELETE behavior across all 6 tenant tables + grants."""
    factory = build_session_factory(constrained_pool_engine)
    suffix = uuid.uuid4().hex[:8]

    async def _seed(label: str) -> dict[str, uuid.UUID]:
        uid = uuid.uuid4()
        org_id = uuid.uuid4()
        ws_id = uuid.uuid4()
        async with factory() as session:
            session.add(
                User(
                    id=uid,
                    email=f"dml-{label}-{suffix}@example.com",
                    password_hash=hash_password("DmlMatrix!2026"),
                    full_name=f"DML User {label}",
                    is_verified=True,
                    is_active=True,
                )
            )
            await session.flush()
            await set_rls_user_context(session, uid)
            session.add(
                Organization(
                    id=org_id,
                    name=f"DML Org {label} {suffix}",
                    slug=f"dml-org-{label}-{suffix}",
                    owner_user_id=uid,
                    default_currency="INR",
                    status="active",
                )
            )
            await session.flush()
            await set_rls_tenant_context(session, organization_id=org_id, user_id=uid)
            session.add(
                OrganizationMembership(
                    organization_id=org_id,
                    user_id=uid,
                    role="org_owner",
                    status="active",
                )
            )
            await session.flush()
            session.add(
                Workspace(
                    id=ws_id,
                    organization_id=org_id,
                    name=f"DML WS {label}",
                    slug=f"dml-ws-{label}",
                    timezone="UTC",
                    is_default=True,
                    status="active",
                )
            )
            await session.flush()
            session.add(
                WorkspaceMembership(
                    organization_id=org_id,
                    workspace_id=ws_id,
                    user_id=uid,
                    role="creator",
                    status="active",
                )
            )
            session.add(
                Invitation(
                    organization_id=org_id,
                    email=f"dml-inv-{label}-{suffix}@example.com",
                    organization_role="member",
                    workspace_assignments=[{"workspace_id": str(ws_id), "role": "viewer"}],
                    token_hash=hash_token(f"dml-token-{label}-{suffix}"),
                    expires_at=(
                        await session.execute(text("SELECT now() + interval '1 day'"))
                    ).scalar_one(),
                    status="pending",
                    invited_by=uid,
                )
            )
            await session.commit()
        return {"user_id": uid, "org_id": org_id, "ws_id": ws_id}

    tenant_a = await _seed("a")
    tenant_b = await _seed("b")

    # Under Tenant A context, verify cross-tenant UPDATE returns 0 rows on all updatable tables
    async with factory() as session:
        await set_rls_tenant_context(
            session,
            organization_id=tenant_a["org_id"],
            workspace_id=tenant_a["ws_id"],
            user_id=tenant_a["user_id"],
        )
        assert (
            await session.execute(
                text("UPDATE workspaces SET name = 'X' WHERE organization_id = :b_org"),
                {"b_org": tenant_b["org_id"]},
            )
        ).rowcount == 0
        assert (
            await session.execute(
                text(
                    "UPDATE organization_memberships SET role = 'member' "
                    "WHERE organization_id = :b_org"
                ),
                {"b_org": tenant_b["org_id"]},
            )
        ).rowcount == 0
        assert (
            await session.execute(
                text(
                    "UPDATE workspace_memberships SET role = 'viewer' "
                    "WHERE organization_id = :b_org"
                ),
                {"b_org": tenant_b["org_id"]},
            )
        ).rowcount == 0
        assert (
            await session.execute(
                text("UPDATE invitations SET status = 'revoked' WHERE organization_id = :b_org"),
                {"b_org": tenant_b["org_id"]},
            )
        ).rowcount == 0

        # Cross-tenant DELETE affects 0 rows on membership tables where DELETE is granted
        assert (
            await session.execute(
                text("DELETE FROM organization_memberships WHERE organization_id = :b_org"),
                {"b_org": tenant_b["org_id"]},
            )
        ).rowcount == 0
        assert (
            await session.execute(
                text("DELETE FROM workspace_memberships WHERE organization_id = :b_org"),
                {"b_org": tenant_b["org_id"]},
            )
        ).rowcount == 0
        await session.rollback()

    # Cross-tenant INSERT blocked by RLS WITH CHECK on org_memberships, ws_memberships,
    # invitations, and tightened audit_logs (even when actor_user_id matches current_user_id!)
    async with factory() as session:
        for stmt, params in (
            (
                text(
                    "INSERT INTO organization_memberships "
                    "(id, organization_id, user_id, role, status) "
                    "VALUES (:id, :b_org, :a_uid, 'member', 'active')"
                ),
                {"id": uuid.uuid4(), "b_org": tenant_b["org_id"], "a_uid": tenant_a["user_id"]},
            ),
            (
                text(
                    "INSERT INTO workspace_memberships "
                    "(id, organization_id, workspace_id, user_id, role, status) "
                    "VALUES (:id, :b_org, :b_ws, :a_uid, 'viewer', 'active')"
                ),
                {
                    "id": uuid.uuid4(),
                    "b_org": tenant_b["org_id"],
                    "b_ws": tenant_b["ws_id"],
                    "a_uid": tenant_a["user_id"],
                },
            ),
            (
                text(
                    "INSERT INTO invitations "
                    "(id, organization_id, email, organization_role, workspace_assignments, "
                    "token_hash, status, expires_at) "
                    "VALUES (:id, :b_org, 'x@example.com', 'member', '[]'::jsonb, "
                    ":tok, 'pending', now() + interval '1 day')"
                ),
                {"id": uuid.uuid4(), "b_org": tenant_b["org_id"], "tok": hash_token(suffix)},
            ),
            (
                text(
                    "INSERT INTO audit_logs "
                    "(id, organization_id, actor_user_id, action, resource_type, result, metadata) "
                    "VALUES (:id, :b_org, :a_uid, 'evil.spoof', 'org', 'success', '{}'::jsonb)"
                ),
                {"id": uuid.uuid4(), "b_org": tenant_b["org_id"], "a_uid": tenant_a["user_id"]},
            ),
        ):
            await set_rls_tenant_context(
                session,
                organization_id=tenant_a["org_id"],
                workspace_id=tenant_a["ws_id"],
                user_id=tenant_a["user_id"],
            )
            with pytest.raises(ProgrammingError):
                await session.execute(stmt, params)
            await session.rollback()

    # Non-deletable tenant and migration tables reject DELETE/DML for contentos_app
    async with factory() as session:
        for forbidden_sql in (
            "DELETE FROM organizations",
            "DELETE FROM workspaces",
            "DELETE FROM invitations",
            "DELETE FROM audit_logs",
            "DELETE FROM alembic_version",
        ):
            await set_rls_tenant_context(
                session, organization_id=tenant_a["org_id"], user_id=tenant_a["user_id"]
            )
            with pytest.raises(ProgrammingError):
                await session.execute(text(forbidden_sql))
            await session.rollback()
