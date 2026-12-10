"""Integration tests for Phase 2 Authentication, Session Rotation, Verification & Password Reset."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import SecretStr

from contentos.infra.config import Settings
from contentos.main import create_app

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_DB_INTEGRATION_TESTS"),
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with live Postgres + Redis to run Phase 2 tests.",
)


def _integration_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        DATABASE_URL=SecretStr(os.environ["DATABASE_URL"]),
        REDIS_URL=SecretStr(os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")),
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=4,
        LOGIN_RATE_LIMIT_WINDOW_SECONDS=60,
        AUTH_TOKEN_RATE_LIMIT_MAX=10,
        AUTH_TOKEN_RATE_LIMIT_WINDOW_SECONDS=60,
    )


async def _register_and_verify(
    client: httpx.AsyncClient,
    *,
    email: str,
    password: str,
    full_name: str = "Test Creator",
    org_name: str = "Test Studio",
) -> dict[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "organization_name": org_name,
        },
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()
    assert reg_body["user"]["email"] == email.lower()
    assert reg_body["email_verification_required"] is True

    mailbox = await client.get("/api/v1/auth/_dev/mailbox", params={"email": email})
    assert mailbox.status_code == 200
    verify_msgs = [m for m in mailbox.json() if m["template_name"] == "email_verification"]
    assert verify_msgs
    verify_token = verify_msgs[-1]["token"]

    ver = await client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver.status_code == 200, ver.text

    return {
        "user_id": reg_body["user"]["id"],
        "organization_id": reg_body["organization_id"],
        "workspace_id": reg_body["default_workspace_id"],
        "verify_token": verify_token,
    }


@pytest.fixture
async def api_client() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(_integration_settings())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://localhost:8000",
        ) as client:
            yield client


@pytest.mark.asyncio
async def test_register_verify_login_refresh_reuse_and_logout_lifecycle(
    api_client: httpx.AsyncClient,
) -> None:
    email = f"phase2-lifecycle-{uuid.uuid4().hex[:10]}@example.com"
    password = "CreatorStrong!2026"

    # Unverified login blocked; duplicate registration returns 409
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Aarav Studio", "email": f"  {email.upper()} ", "password": password},
    )
    assert reg.status_code == 201
    dup = await api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dup", "email": email, "password": password},
    )
    assert dup.status_code == 409

    unverified_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert unverified_login.status_code == 403

    # Fetch verification token from dev mailbox, verify once, reuse rejected
    mailbox = await api_client.get("/api/v1/auth/_dev/mailbox", params={"email": email})
    verify_token = [m for m in mailbox.json() if m["template_name"] == "email_verification"][-1][
        "token"
    ]
    assert (
        await api_client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    ).status_code == 200
    assert (
        await api_client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    ).status_code == 400

    # Login sets HttpOnly refresh cookie and returns access token
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    login_data = login.json()
    access_token = login_data["access_token"]
    assert login_data["token_type"] == "bearer"
    assert "contentos_refresh_token" in api_client.cookies
    first_refresh_cookie = api_client.cookies.get("contentos_refresh_token")
    assert first_refresh_cookie is not None

    # /auth/me returns safe info without hashes/secrets
    me = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert me.status_code == 200
    me_body = me.json()
    assert me_body["user"]["email"] == email
    assert "password_hash" not in me_body["user"]
    assert len(me_body["organizations"]) == 1
    assert me_body["organizations"][0]["org_role"] == "org_owner"

    # Cross-origin CSRF Origin check rejects untrusted origin on cookie-auth /refresh
    bad_csrf = await api_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "https://attacker.example"},
    )
    assert bad_csrf.status_code == 403

    # Valid refresh rotates cookie and returns new access token
    ref = await api_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:3000"},
    )
    assert ref.status_code == 200, ref.text
    rotated_cookie = api_client.cookies.get("contentos_refresh_token")
    assert rotated_cookie is not None
    assert rotated_cookie != first_refresh_cookie
    new_access_token = ref.json()["access_token"]

    # Reuse old refresh token -> detects theft -> 401 AND revokes entire session family!
    api_client.cookies.set("contentos_refresh_token", first_refresh_cookie, path="/api/v1/auth")
    reuse_resp = await api_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:3000"},
    )
    assert reuse_resp.status_code == 401

    # Even the previously rotated cookie is now revoked
    api_client.cookies.set("contentos_refresh_token", rotated_cookie, path="/api/v1/auth")
    after_revoke = await api_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:3000"},
    )
    assert after_revoke.status_code == 401

    # Old access token's underlying session is revoked -> /auth/me fails 401
    revoked_me = await api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_access_token}"},
    )
    assert revoked_me.status_code == 401


@pytest.mark.asyncio
async def test_login_rate_limiting_and_generic_error_messages(
    api_client: httpx.AsyncClient,
) -> None:
    email = f"phase2-ratelimit-{uuid.uuid4().hex[:10]}@example.com"
    await _register_and_verify(api_client, email=email, password="ValidPassword!2026")

    # Test wrong password against existing user vs non-existent user give identical generic 401
    r_existing = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword!999"},
    )
    r_missing = await api_client.post(
        "/api/v1/auth/login",
        json={
            "email": f"missing-{uuid.uuid4().hex[:8]}@example.com",
            "password": "WrongPassword!999",
        },
    )
    assert r_existing.status_code == 401
    assert r_missing.status_code == 401
    assert r_existing.json()["message"] == r_missing.json()["message"]

    # Exhaust attempts (limit configured to 4 in _integration_settings)
    for _ in range(3):
        await api_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "WrongPassword!999"},
        )
    throttled = await api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword!999"},
    )
    assert throttled.status_code == 429


@pytest.mark.asyncio
async def test_password_reset_revokes_active_sessions_and_is_single_use(
    api_client: httpx.AsyncClient,
) -> None:
    email = f"phase2-reset-{uuid.uuid4().hex[:10]}@example.com"
    old_pw = "InitialPass!2026"
    new_pw = "UpdatedPass!2026"
    await _register_and_verify(api_client, email=email, password=old_pw)

    login1 = await api_client.post("/api/v1/auth/login", json={"email": email, "password": old_pw})
    assert login1.status_code == 200
    token1 = login1.json()["access_token"]

    # Generic response even for unknown email
    unknown_reset = await api_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": f"no-user-{uuid.uuid4().hex[:8]}@example.com"},
    )
    assert unknown_reset.status_code == 200

    known_reset = await api_client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert known_reset.status_code == 200
    assert unknown_reset.json()["message"] == known_reset.json()["message"]

    mailbox = await api_client.get("/api/v1/auth/_dev/mailbox", params={"email": email})
    reset_token = [m for m in mailbox.json() if m["template_name"] == "password_reset"][-1]["token"]

    reset_ok = await api_client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": new_pw},
    )
    assert reset_ok.status_code == 200

    # Prior session must be revoked
    assert (
        await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token1}"})
    ).status_code == 401

    # Single-use reset token rejected on second attempt
    assert (
        await api_client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "AnotherPass!2026"},
        )
    ).status_code == 400

    # Old password fails, new password works
    assert (
        await api_client.post("/api/v1/auth/login", json={"email": email, "password": old_pw})
    ).status_code == 401
    login2 = await api_client.post("/api/v1/auth/login", json={"email": email, "password": new_pw})
    assert login2.status_code == 200


@pytest.mark.asyncio
async def test_user_profile_sessions_and_logout_all(api_client: httpx.AsyncClient) -> None:
    email = f"phase2-profile-{uuid.uuid4().hex[:10]}@example.com"
    pw = "ProfilePass!2026"
    await _register_and_verify(api_client, email=email, password=pw)

    login_a = await api_client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    token_a = login_a.json()["access_token"]
    login_b = await api_client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    token_b = login_b.json()["access_token"]

    # Update profile name & timezone
    patch = await api_client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"full_name": "Updated Creator Name", "timezone": "Asia/Kolkata"},
    )
    assert patch.status_code == 200
    assert patch.json()["full_name"] == "Updated Creator Name"
    assert patch.json()["timezone"] == "Asia/Kolkata"

    # List sessions returns 2 active sessions
    sessions_resp = await api_client.get(
        "/api/v1/users/me/sessions",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert sessions_resp.status_code == 200
    sessions = sessions_resp.json()
    assert len(sessions) == 2

    # Revoke first session explicitly, verify token_a stops working
    other_session = [s for s in sessions if not s["is_current"]][0]
    del_resp = await api_client.delete(
        f"/api/v1/users/me/sessions/{other_session['id']}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert del_resp.status_code == 200
    assert (
        await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_a}"})
    ).status_code == 401

    # Logout-all revokes remaining session_b too
    logout_all = await api_client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {token_b}", "Origin": "http://localhost:3000"},
    )
    assert logout_all.status_code == 200
    assert (
        await api_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_b}"})
    ).status_code == 401
