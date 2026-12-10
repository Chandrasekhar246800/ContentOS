"""HTTP-level Cross-Tenant IDOR and Privilege Escalation Matrix Tests (Phase 2)."""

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
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with live Postgres + Redis to run Phase 2 IDOR tests.",
)


def _settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        DATABASE_URL=SecretStr(os.environ["DATABASE_URL"]),
        REDIS_URL=SecretStr(os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")),
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=20,
    )


async def _provision_tenant_owner(client: httpx.AsyncClient, label: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"idor-{label}-{suffix}@example.com"
    password = "IdorStrongPass!2026"
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": f"Owner {label}",
            "email": email,
            "password": password,
            "organization_name": f"Tenant {label} {suffix}",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.json()

    mailbox = await client.get("/api/v1/auth/_dev/mailbox", params={"email": email})
    token = [m for m in mailbox.json() if m["template_name"] == "email_verification"][-1]["token"]
    assert (
        await client.post("/api/v1/auth/verify-email", json={"token": token})
    ).status_code == 200

    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200

    return {
        "user_id": reg_body["user"]["id"],
        "organization_id": reg_body["organization_id"],
        "workspace_id": reg_body["default_workspace_id"],
        "access_token": login.json()["access_token"],
    }


@pytest.fixture
async def api_client() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(_settings())
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://localhost:8000",
        ) as client:
            yield client


@pytest.mark.asyncio
async def test_cross_tenant_idor_matrix(api_client: httpx.AsyncClient) -> None:
    tenant_a = await _provision_tenant_owner(api_client, "a")
    tenant_b = await _provision_tenant_owner(api_client, "b")

    a_headers = {
        "Authorization": f"Bearer {tenant_a['access_token']}",
        "X-Workspace-Id": tenant_a["workspace_id"],
    }
    b_org = tenant_b["organization_id"]
    b_ws = tenant_b["workspace_id"]
    b_user = tenant_b["user_id"]

    # Create an invitation inside Tenant B so we have a valid invitation UUID to probe
    b_headers = {
        "Authorization": f"Bearer {tenant_b['access_token']}",
        "X-Workspace-Id": b_ws,
    }
    b_inv = await api_client.post(
        f"/api/v1/organizations/{b_org}/invitations",
        headers=b_headers,
        json={
            "email": f"b-guest-{uuid.uuid4().hex[:6]}@example.com",
            "organization_role": "member",
            "workspace_assignments": [{"workspace_id": b_ws, "role": "viewer"}],
        },
    )
    assert b_inv.status_code == 201
    b_inv_id = b_inv.json()["id"]

    # Fetch Tenant B's active session ID to probe cross-user session revocation
    b_sessions = (await api_client.get("/api/v1/users/me/sessions", headers=b_headers)).json()
    b_session_id = b_sessions[0]["id"]

    # Exhaustive cross-tenant IDOR checks from Tenant A -> Tenant B resources
    idor_requests = [
        ("GET", f"/api/v1/organizations/{b_org}", None),
        ("PATCH", f"/api/v1/organizations/{b_org}", {"name": "Hijacked"}),
        ("GET", f"/api/v1/organizations/{b_org}/workspaces", None),
        (
            "POST",
            f"/api/v1/organizations/{b_org}/workspaces",
            {"name": "Rogue WS", "timezone": "UTC"},
        ),
        ("GET", f"/api/v1/organizations/{b_org}/members", None),
        (
            "PATCH",
            f"/api/v1/organizations/{b_org}/members/{b_user}",
            {"org_role": "member"},
        ),
        ("DELETE", f"/api/v1/organizations/{b_org}/members/{b_user}", None),
        ("GET", f"/api/v1/organizations/{b_org}/invitations", None),
        (
            "POST",
            f"/api/v1/organizations/{b_org}/invitations",
            {
                "email": "attacker@example.com",
                "organization_role": "org_admin",
                "workspace_assignments": [{"workspace_id": b_ws, "role": "manager"}],
            },
        ),
        ("POST", f"/api/v1/organizations/{b_org}/invitations/{b_inv_id}/resend", None),
        ("DELETE", f"/api/v1/organizations/{b_org}/invitations/{b_inv_id}", None),
        ("GET", f"/api/v1/organizations/{b_org}/audit-logs", None),
        ("GET", f"/api/v1/organizations/{b_org}/finance-access-check", None),
        ("GET", f"/api/v1/workspaces/{b_ws}", None),
        ("PATCH", f"/api/v1/workspaces/{b_ws}", {"name": "Hijacked WS"}),
        ("POST", f"/api/v1/workspaces/{b_ws}/select", None),
    ]

    for method, url, body in idor_requests:
        resp = await api_client.request(method, url, headers=a_headers, json=body)
        assert (
            resp.status_code == 403
        ), f"IDOR leak on {method} {url}: {resp.status_code} {resp.text}"

    # Cross-user session deletion returns 404 (not found under caller's user_id filter)
    session_idor = await api_client.delete(
        f"/api/v1/users/me/sessions/{b_session_id}", headers=a_headers
    )
    assert session_idor.status_code == 404

    # Header spoofing: Tenant A sends Tenant B's X-Workspace-Id to Tenant A's org endpoint
    spoof_ws_header = {
        "Authorization": f"Bearer {tenant_a['access_token']}",
        "X-Workspace-Id": b_ws,
    }
    spoof_resp = await api_client.get(
        f"/api/v1/organizations/{tenant_a['organization_id']}",
        headers=spoof_ws_header,
    )
    assert spoof_resp.status_code == 403
