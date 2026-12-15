"""Phase 2 security closeout regression tests covering CSRF, CORS, sessions, RBAC, and prod."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from contentos.core.models import RefreshTokenRecord, User
from contentos.infra.config import Settings
from contentos.infra.db import build_session_factory
from contentos.main import create_app

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_DB_INTEGRATION_TESTS"),
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with live Postgres + Redis to run closeout tests.",
)


def _test_settings(*, app_env: str = "test") -> Settings:
    signing = (
        "closeout-production-signing-key-at-least-32-chars!!"
        if app_env in ("staging", "production")
        else "dev-only-insecure-jwt-signing-key-change-in-production-32chars"
    )
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV=app_env,  # type: ignore[arg-type]
        DATABASE_URL=SecretStr(os.environ["DATABASE_URL"]),
        REDIS_URL=SecretStr(os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")),
        JWT_SIGNING_KEY=SecretStr(signing),
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=30,
        AUTH_TOKEN_RATE_LIMIT_MAX=30,
    )


async def _register_verify_login(
    client: httpx.AsyncClient,
    *,
    email: str,
    password: str,
    full_name: str = "Closeout User",
    org_name: str | None = None,
) -> dict[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "organization_name": org_name or f"Org {uuid.uuid4().hex[:6]}",
        },
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()

    mailbox = await client.get("/api/v1/auth/_dev/mailbox", params={"email": email})
    assert mailbox.status_code == 200
    token = [m for m in mailbox.json() if m["template_name"] == "email_verification"][-1]["token"]
    assert (
        await client.post("/api/v1/auth/verify-email", json={"token": token})
    ).status_code == 200

    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {
        "user_id": reg_body["user"]["id"],
        "organization_id": reg_body["organization_id"],
        "workspace_id": reg_body["default_workspace_id"],
        "access_token": login.json()["access_token"],
    }


@pytest.fixture
async def api_client() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(_test_settings())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost:8000") as c:
            yield c


def test_cors_wildcard_and_production_debug_rejected_by_settings() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            DATABASE_URL=SecretStr("postgresql+asyncpg://u:p@localhost:5432/db"),
            REDIS_URL=SecretStr("redis://localhost:6379/0"),
            CORS_ORIGINS="*",
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            APP_ENV="production",
            API_DEBUG=True,
            DATABASE_URL=SecretStr("postgresql+asyncpg://u:p@localhost:5432/db"),
            REDIS_URL=SecretStr("redis://localhost:6379/0"),
            JWT_SIGNING_KEY=SecretStr("prod-test-signing-key-with-at-least-32-chars!!"),
        )


@pytest.mark.asyncio
async def test_csrf_origin_referer_and_cors_enforcement(api_client: httpx.AsyncClient) -> None:
    email = f"csrf-{uuid.uuid4().hex[:8]}@example.com"
    user = await _register_verify_login(api_client, email=email, password="CsrfStrongPass!2026")
    headers = {"Authorization": f"Bearer {user['access_token']}"}

    # CORS preflight allows configured origin with credentials, rejects unknown origin
    preflight_ok = await api_client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight_ok.status_code == 200
    assert preflight_ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert preflight_ok.headers.get("access-control-allow-credentials") == "true"

    preflight_bad = await api_client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in preflight_bad.headers

    # Missing Origin & Referer rejected fail-closed (403) on /refresh, /logout, /logout-all
    assert (await api_client.post("/api/v1/auth/refresh")).status_code == 403
    assert (await api_client.post("/api/v1/auth/logout", headers=headers)).status_code == 403
    assert (await api_client.post("/api/v1/auth/logout-all", headers=headers)).status_code == 403

    # Origin: null and evil Referer rejected (403)
    assert (
        await api_client.post("/api/v1/auth/refresh", headers={"Origin": "null"})
    ).status_code == 403
    assert (
        await api_client.post(
            "/api/v1/auth/refresh",
            headers={"Referer": "https://evil.example/attack"},
        )
    ).status_code == 403

    # Valid Referer accepted without Origin and rotates token
    ref_ok = await api_client.post(
        "/api/v1/auth/refresh",
        headers={"Referer": "http://localhost:3000/app/account/security"},
    )
    assert ref_ok.status_code == 200


@pytest.mark.asyncio
async def test_change_password_revokes_other_sessions_and_refresh_records(
    api_client: httpx.AsyncClient,
) -> None:
    email = f"chpw-{uuid.uuid4().hex[:8]}@example.com"
    old_pw = "OldCloseout!2026"
    new_pw = "NewCloseout!2026"
    await _register_verify_login(api_client, email=email, password=old_pw)

    # Create a second independent browser session (Device B)
    app = create_app(_test_settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://localhost:8000",
        ) as device_b,
    ):
        login_b = await device_b.post(
            "/api/v1/auth/login", json={"email": email, "password": old_pw}
        )
        assert login_b.status_code == 200
        token_b = login_b.json()["access_token"]

        login_a = await api_client.post(
            "/api/v1/auth/login", json={"email": email, "password": old_pw}
        )
        assert login_a.status_code == 200
        token_a = login_a.json()["access_token"]

        # Device A changes password -> current session A remains valid, Device B revoked
        ch = await api_client.post(
            "/api/v1/users/me/change-password",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"current_password": old_pw, "new_password": new_pw},
        )
        assert ch.status_code == 200

        assert (
            await device_b.get(
                "/api/v1/auth/me", headers={"Authorization": f"Bearer {token_b}"}
            )
        ).status_code == 401
        assert (
            await device_b.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:3000"},
            )
        ).status_code == 401

    # Verify DB RefreshTokenRecord rows for revoked session were also marked revoked_at
    engine: AsyncEngine = create_async_engine(os.environ["DATABASE_URL"])
    try:
        factory = build_session_factory(engine)
        async with factory() as db:
            uid = (await db.execute(select(User.id).where(User.email == email))).scalar_one()
            tokens = (
                (
                    await db.execute(
                        select(RefreshTokenRecord).where(RefreshTokenRecord.user_id == uid)
                    )
                )
                .scalars()
                .all()
            )
            revoked_count = sum(1 for item in tokens if item.revoked_at is not None)
            assert revoked_count >= 2
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_refresh_race_and_family_revocation() -> None:
    app = create_app(_test_settings())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://localhost:8000"
        ) as client:
            email = f"race-{uuid.uuid4().hex[:8]}@example.com"
            pw = "RaceCondition!2026"
            await _register_verify_login(client, email=email, password=pw)
            raw_cookie = client.cookies.get("contentos_refresh_token")
            assert raw_cookie is not None

        # Fire two concurrent refresh requests with identical cookie across two clients
        async with (
            httpx.AsyncClient(transport=transport, base_url="http://localhost:8000") as c1,
            httpx.AsyncClient(transport=transport, base_url="http://localhost:8000") as c2,
        ):
            c1.cookies.set("contentos_refresh_token", raw_cookie, path="/api/v1/auth")
            c2.cookies.set("contentos_refresh_token", raw_cookie, path="/api/v1/auth")
            r1, r2 = await asyncio.gather(
                c1.post("/api/v1/auth/refresh", headers={"Origin": "http://localhost:3000"}),
                c2.post("/api/v1/auth/refresh", headers={"Origin": "http://localhost:3000"}),
            )
            codes = sorted([r1.status_code, r2.status_code])
            assert codes == [200, 401], f"Unexpected concurrent refresh codes: {codes}"

            # Entire session family was revoked by the reuse loser -> winner's token is also dead!
            winner = r1 if r1.status_code == 200 else r2
            winner_client = c1 if r1.status_code == 200 else c2
            winner_access = winner.json()["access_token"]
            assert (
                await winner_client.post(
                    "/api/v1/auth/refresh", headers={"Origin": "http://localhost:3000"}
                )
            ).status_code == 401
            assert (
                await winner_client.get(
                    "/api/v1/auth/me", headers={"Authorization": f"Bearer {winner_access}"}
                )
            ).status_code == 401


@pytest.mark.asyncio
async def test_seven_role_rbac_platform_admin_and_workspace_isolation(
    api_client: httpx.AsyncClient,
) -> None:
    suffix = uuid.uuid4().hex[:8]
    owner = await _register_verify_login(
        api_client, email=f"rbac-owner-{suffix}@example.com", password="RbacStrong!2026"
    )
    guest = await _register_verify_login(
        api_client, email=f"rbac-guest-{suffix}@example.com", password="RbacStrong!2026"
    )
    padmin = await _register_verify_login(
        api_client, email=f"rbac-admin-{suffix}@example.com", password="RbacStrong!2026"
    )

    # Elevate padmin user's platform flag in DB directly (no public endpoint exists for this)
    mig_engine = create_async_engine(
        os.environ["DATABASE_MIGRATION_URL"].replace("+psycopg", "+asyncpg")
    )
    try:
        mig_factory = build_session_factory(mig_engine)
        async with mig_factory() as db:
            u = (
                await db.execute(select(User).where(User.id == uuid.UUID(padmin["user_id"])))
            ).scalar_one()
            u.is_platform_admin = True
            await db.commit()
    finally:
        await mig_engine.dispose()

    org_id = owner["organization_id"]
    ws1_id = owner["workspace_id"]
    owner_headers = {
        "Authorization": f"Bearer {owner['access_token']}",
        "X-Workspace-Id": ws1_id,
    }

    # Platform admin MUST NOT automatically access private tenant org or finance data
    padmin_headers = {
        "Authorization": f"Bearer {padmin['access_token']}",
        "X-Workspace-Id": ws1_id,
    }
    assert (
        await api_client.get(f"/api/v1/organizations/{org_id}", headers=padmin_headers)
    ).status_code == 403
    assert (
        await api_client.get(
            f"/api/v1/organizations/{org_id}/finance-access-check", headers=padmin_headers
        )
    ).status_code == 403

    # Owner creates second workspace ws2; invites guest ONLY to ws1 as 'viewer'
    ws2 = await api_client.post(
        f"/api/v1/organizations/{org_id}/workspaces",
        headers=owner_headers,
        json={"name": "Restricted WS2", "timezone": "UTC"},
    )
    assert ws2.status_code == 201
    ws2_id = ws2.json()["id"]

    inv = await api_client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        headers=owner_headers,
        json={
            "email": f"rbac-guest-{suffix}@example.com",
            "organization_role": "member",
            "workspace_assignments": [{"workspace_id": ws1_id, "role": "viewer"}],
        },
    )
    assert inv.status_code == 201
    mailbox = await api_client.get(
        "/api/v1/auth/_dev/mailbox", params={"email": f"rbac-guest-{suffix}@example.com"}
    )
    inv_token = [m for m in mailbox.json() if m["template_name"] == "team_invitation"][-1]["token"]
    assert (
        await api_client.post(
            "/api/v1/invitations/accept",
            headers={"Authorization": f"Bearer {guest['access_token']}"},
            json={"token": inv_token},
        )
    ).status_code == 200

    guest_ws1_headers = {
        "Authorization": f"Bearer {guest['access_token']}",
        "X-Workspace-Id": ws1_id,
    }
    # Workspace isolation inside same org: guest cannot see/select ws2, but CAN select ws1
    visible_ws = (
        await api_client.get(
            f"/api/v1/organizations/{org_id}/workspaces", headers=guest_ws1_headers
        )
    ).json()
    assert [item["id"] for item in visible_ws] == [ws1_id]
    assert (
        await api_client.post(f"/api/v1/workspaces/{ws2_id}/select", headers=guest_ws1_headers)
    ).status_code == 403
    assert (
        await api_client.post(f"/api/v1/workspaces/{ws1_id}/select", headers=guest_ws1_headers)
    ).status_code == 200

    # Role matrix checks: viewer -> creator -> manager -> finance_manager -> org_admin
    for ws_role, can_update_ws in (("viewer", False), ("creator", False), ("manager", True)):
        assert (
            await api_client.patch(
                f"/api/v1/organizations/{org_id}/members/{guest['user_id']}",
                headers=owner_headers,
                json={"workspace_assignments": [{"workspace_id": ws1_id, "role": ws_role}]},
            )
        ).status_code == 200
        assert (
            await api_client.get(
                f"/api/v1/organizations/{org_id}/finance-access-check", headers=guest_ws1_headers
            )
        ).status_code == 403
        assert (
            await api_client.get(
                f"/api/v1/organizations/{org_id}/audit-logs", headers=guest_ws1_headers
            )
        ).status_code == 403
        ws_patch = await api_client.patch(
            f"/api/v1/workspaces/{ws1_id}",
            headers=guest_ws1_headers,
            json={"name": f"WS Updated by {ws_role}"},
        )
        assert ws_patch.status_code == (200 if can_update_ws else 403)

    # finance_manager: finance + audit allowed, team invite denied
    assert (
        await api_client.patch(
            f"/api/v1/organizations/{org_id}/members/{guest['user_id']}",
            headers=owner_headers,
            json={"org_role": "finance_manager"},
        )
    ).status_code == 200
    assert (
        await api_client.get(
            f"/api/v1/organizations/{org_id}/finance-access-check", headers=guest_ws1_headers
        )
    ).status_code == 200
    assert (
        await api_client.get(
            f"/api/v1/organizations/{org_id}/audit-logs", headers=guest_ws1_headers
        )
    ).status_code == 200
    assert (
        await api_client.post(
            f"/api/v1/organizations/{org_id}/invitations",
            headers=guest_ws1_headers,
            json={
                "email": f"blocked-{suffix}@example.com",
                "organization_role": "member",
                "workspace_assignments": [{"workspace_id": ws1_id, "role": "viewer"}],
            },
        )
    ).status_code == 403

    # Revoke org membership -> immediate workspace access loss and exclusion from /auth/me
    assert (
        await api_client.delete(
            f"/api/v1/organizations/{org_id}/members/{guest['user_id']}",
            headers=owner_headers,
        )
    ).status_code == 200
    assert (
        await api_client.post(f"/api/v1/workspaces/{ws1_id}/select", headers=guest_ws1_headers)
    ).status_code == 403
    me_after = (
        await api_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {guest['access_token']}"}
        )
    ).json()
    assert not any(org["id"] == org_id for org in me_after["organizations"])


@pytest.mark.asyncio
async def test_production_config_hides_dev_mailbox_and_enforces_secure_cookies() -> None:
    prod_settings = _test_settings(app_env="production")
    assert prod_settings.COOKIE_SECURE is True
    app = create_app(prod_settings)

    # Pre-seed an active verified account via test-settings app, then probe under production app
    test_app = create_app(_test_settings(app_env="test"))
    email = f"prod-probe-{uuid.uuid4().hex[:8]}@example.com"
    pw = "ProdProbePass!2026"
    async with (
        test_app.router.lifespan_context(test_app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=test_app), base_url="http://localhost:8000"
        ) as setup_client,
    ):
        await _register_verify_login(setup_client, email=email, password=pw)

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://api.contentos.app"
        ) as prod_client,
    ):
        assert (await prod_client.get("/api/v1/auth/_dev/mailbox")).status_code == 404
        assert (await prod_client.get("/docs")).status_code == 404
        assert (await prod_client.get("/redoc")).status_code == 404
        assert (await prod_client.get("/openapi.json")).status_code == 404

        login = await prod_client.post(
            "/api/v1/auth/login", json={"email": email, "password": pw}
        )
        assert login.status_code == 200
        set_cookie = login.headers.get("set-cookie", "")
        assert "HttpOnly" in set_cookie
        assert "Secure" in set_cookie
        assert "SameSite=lax" in set_cookie.lower() or "samesite=lax" in set_cookie.lower()
        assert "Path=/api/v1/auth" in set_cookie
        assert "password_hash" not in login.text
