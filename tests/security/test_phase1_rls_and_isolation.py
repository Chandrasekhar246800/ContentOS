"""Security & PostgreSQL RLS verification for Phase 1 Creator Onboarding and Persona Engine."""

from __future__ import annotations

import os
import uuid

import httpx
import psycopg
import pytest
from pydantic import SecretStr

from contentos.infra.config import Settings
from contentos.main import create_app
from tests.integration.test_phase1_onboarding_persona_api import (
    _populate_steps,
    _register_verify_login,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_DB_INTEGRATION_TESTS"),
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with live Postgres + Redis to verify Phase 1 RLS.",
)


def _settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        DATABASE_URL=SecretStr(os.environ["DATABASE_URL"]),
        REDIS_URL=SecretStr(os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")),
        CLOUD_AI_ENABLED=False,
        OLLAMA_MAX_RETRIES=0,
    )


async def test_cross_tenant_idor_and_viewer_rbac_blocked() -> None:
    app = create_app(_settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client,
    ):
        suffix = uuid.uuid4().hex[:8]
        tok_a, org_a, ws_a = await _register_verify_login(
            client,
            email=f"tenant-a-{suffix}@example.com",
            password="TenantStrong!2026",
            full_name="Tenant A Owner",
            org_name=f"OrgA {suffix}",
        )
        tok_b, _org_b, ws_b = await _register_verify_login(
            client,
            email=f"tenant-b-{suffix}@example.com",
            password="TenantStrong!2026",
            full_name="Tenant B Owner",
            org_name=f"OrgB {suffix}",
        )

        headers_a = {"Authorization": f"Bearer {tok_a}", "X-Workspace-Id": ws_a}
        await client.post("/api/v1/creators/onboarding/start", headers=headers_a, json={})
        await _populate_steps(client, headers_a)
        done_a = await client.post(
            "/api/v1/creators/onboarding/complete",
            headers=headers_a,
            json={"idempotency_key": f"a-{suffix}", "locked_fields": [], "use_ai_summary": False},
        )
        assert done_a.status_code == 200

        # Tenant B tries supplying Tenant A's workspace ID -> denied 403
        spoof = await client.get(
            "/api/v1/personas/active",
            headers={"Authorization": f"Bearer {tok_b}", "X-Workspace-Id": ws_a},
        )
        assert spoof.status_code == 403

        # Tenant B in own workspace cannot see Tenant A's persona -> 404
        own_b = await client.get(
            "/api/v1/personas/active",
            headers={"Authorization": f"Bearer {tok_b}", "X-Workspace-Id": ws_b},
        )
        assert own_b.status_code == 404

        # Invite a viewer to Org A / Workspace A -> read allowed, mutation denied 403
        inv = await client.post(
            f"/api/v1/organizations/{org_a}/invitations",
            headers=headers_a,
            json={
                "email": f"viewer-a-{suffix}@example.com",
                "organization_role": "member",
                "workspace_assignments": [
                    {"workspace_id": ws_a, "role": "viewer"},
                ],
            },
        )
        assert inv.status_code == 201, inv.text

        tok_v, _, _ = await _register_verify_login(
            client,
            email=f"viewer-a-{suffix}@example.com",
            password="ViewerStrong!2026",
            full_name="Viewer User",
            org_name=f"ViewerOwnOrg {suffix}",
        )
        mailbox = await client.get(
            "/api/v1/auth/_dev/mailbox",
            params={"email": f"viewer-a-{suffix}@example.com"},
        )
        inv_tok = [m for m in mailbox.json() if m["template_name"] == "team_invitation"][-1][
            "token"
        ]
        acc = await client.post(
            "/api/v1/invitations/accept",
            headers={"Authorization": f"Bearer {tok_v}"},
            json={"token": inv_tok},
        )
        assert acc.status_code == 200

        viewer_headers = {"Authorization": f"Bearer {tok_v}", "X-Workspace-Id": ws_a}
        read_persona = await client.get("/api/v1/personas/active", headers=viewer_headers)
        assert read_persona.status_code == 200

        edit_denied = await client.put(
            "/api/v1/personas/active",
            headers=viewer_headers,
            json={"change_summary": "Viewer edit attempt"},
        )
        assert edit_denied.status_code == 403

        lock_denied = await client.post(
            "/api/v1/personas/lock",
            headers=viewer_headers,
            json={"fields": ["summary_text"]},
        )
        assert lock_denied.status_code == 403


def test_postgres_force_rls_and_persona_version_immutability_under_contentos_app() -> None:
    sync_dsn = os.environ["DATABASE_URL"].replace("+asyncpg", "")
    with psycopg.connect(sync_dsn) as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT relname, relrowsecurity, relforcerowsecurity
                FROM pg_class
                WHERE relname IN (
                    'creator_profiles',
                    'creator_onboarding_sessions',
                    'creator_personas',
                    'persona_versions'
                )
                ORDER BY relname
                """
            )
            rows = cur.fetchall()
            assert len(rows) == 4
            for name, rls_on, force_on in rows:
                assert rls_on is True, f"{name} missing ENABLE ROW LEVEL SECURITY"
                assert force_on is True, f"{name} missing FORCE ROW LEVEL SECURITY"

            # Without tenant GUC set, contentos_app sees zero rows across all 4 tables
            for tbl in (
                "creator_profiles",
                "creator_onboarding_sessions",
                "creator_personas",
                "persona_versions",
            ):
                cur.execute(f"SELECT count(*) FROM {tbl}")  # noqa: S608
                count_row = cur.fetchone()
                assert count_row is not None and count_row[0] == 0

            # UPDATE and DELETE must be denied by PostgreSQL grants on persona_versions
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute("UPDATE persona_versions SET summary_text = 'tampered'")
            conn.rollback()

            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute("DELETE FROM persona_versions")
            conn.rollback()
