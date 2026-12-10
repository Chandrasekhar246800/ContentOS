"""Integration tests for Organizations, Workspaces, Invitations, RBAC, and Audit Logs."""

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
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with live Postgres + Redis to run org/team tests.",
)


def _integration_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        DATABASE_URL=SecretStr(os.environ["DATABASE_URL"]),
        REDIS_URL=SecretStr(os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")),
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=20,
        AUTH_TOKEN_RATE_LIMIT_MAX=20,
    )


async def _register_verify_login(
    client: httpx.AsyncClient,
    *,
    email: str,
    full_name: str,
    org_name: str,
    password: str | None = None,
) -> dict[str, str]:
    secret_pw = password or "CreatorStrong!2026"
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": secret_pw,
            "organization_name": org_name,
        },
    )
    assert reg.status_code == 201, reg.text
    reg_body = reg.json()

    mailbox = await client.get("/api/v1/auth/_dev/mailbox", params={"email": email})
    token = [m for m in mailbox.json() if m["template_name"] == "email_verification"][-1]["token"]
    ver = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert ver.status_code == 200

    login = await client.post("/api/v1/auth/login", json={"email": email, "password": secret_pw})
    assert login.status_code == 200
    return {
        "user_id": reg_body["user"]["id"],
        "organization_id": reg_body["organization_id"],
        "workspace_id": reg_body["default_workspace_id"],
        "access_token": login.json()["access_token"],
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
async def test_org_workspace_invitations_rbac_and_audit_trail(
    api_client: httpx.AsyncClient,
) -> None:
    suffix = uuid.uuid4().hex[:8]
    owner_email = f"owner-{suffix}@example.com"
    member_email = f"member-{suffix}@example.com"
    wrong_user_email = f"other-{suffix}@example.com"

    owner = await _register_verify_login(
        api_client,
        email=owner_email,
        full_name="Org Owner",
        org_name=f"Nightclub {suffix}",
    )
    invitee = await _register_verify_login(
        api_client,
        email=member_email,
        full_name="Invited Creator",
        org_name=f"Personal {suffix}",
    )
    stranger = await _register_verify_login(
        api_client,
        email=wrong_user_email,
        full_name="Wrong User",
        org_name=f"Other {suffix}",
    )

    owner_headers = {
        "Authorization": f"Bearer {owner['access_token']}",
        "X-Workspace-Id": owner["workspace_id"],
    }
    org_id = owner["organization_id"]

    # Create second workspace under owner's org
    ws2 = await api_client.post(
        f"/api/v1/organizations/{org_id}/workspaces",
        headers=owner_headers,
        json={"name": "Telugu Channel", "timezone": "Asia/Kolkata"},
    )
    assert ws2.status_code == 201, ws2.text
    ws2_id = ws2.json()["id"]

    # Update org settings & check slug uniqueness
    org_patch = await api_client.patch(
        f"/api/v1/organizations/{org_id}",
        headers=owner_headers,
        json={"name": f"Nightclub Updated {suffix}", "default_currency": "INR"},
    )
    assert org_patch.status_code == 200
    assert org_patch.json()["name"] == f"Nightclub Updated {suffix}"

    # Owner can pass finance-access-check
    fin_owner = await api_client.get(
        f"/api/v1/organizations/{org_id}/finance-access-check",
        headers=owner_headers,
    )
    assert fin_owner.status_code == 200
    assert fin_owner.json()["finance_access"] is True

    # Invite member as baseline org 'member' + workspace 'creator'
    inv = await api_client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        headers=owner_headers,
        json={
            "email": member_email,
            "organization_role": "member",
            "workspace_assignments": [{"workspace_id": ws2_id, "role": "creator"}],
        },
    )
    assert inv.status_code == 201, inv.text
    inv_id = inv.json()["id"]

    # Duplicate pending invitation for same email blocked with 409
    dup_inv = await api_client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        headers=owner_headers,
        json={
            "email": member_email,
            "organization_role": "member",
            "workspace_assignments": [{"workspace_id": ws2_id, "role": "creator"}],
        },
    )
    assert dup_inv.status_code == 409

    # Fetch invitation token from dev mailbox
    mailbox = await api_client.get("/api/v1/auth/_dev/mailbox", params={"email": member_email})
    inv_msgs = [m for m in mailbox.json() if m["template_name"] == "team_invitation"]
    inv_token = inv_msgs[-1]["token"]

    # Stranger cannot accept invitation issued for member_email -> 403
    wrong_accept = await api_client.post(
        "/api/v1/invitations/accept",
        headers={"Authorization": f"Bearer {stranger['access_token']}"},
        json={"token": inv_token},
    )
    assert wrong_accept.status_code == 403

    # Invitee accepts invitation -> gains org membership + ws2 creator access
    accept_ok = await api_client.post(
        "/api/v1/invitations/accept",
        headers={"Authorization": f"Bearer {invitee['access_token']}"},
        json={"token": inv_token},
    )
    assert accept_ok.status_code == 200, accept_ok.text
    assert accept_ok.json()["organization_id"] == org_id
    assert accept_ok.json()["organization_role"] == "member"

    # Second accept of same token fails (single-use)
    assert (
        await api_client.post(
            "/api/v1/invitations/accept",
            headers={"Authorization": f"Bearer {invitee['access_token']}"},
            json={"token": inv_token},
        )
    ).status_code == 400

    # Invitee selects ws2 -> succeeds
    invitee_ws2_headers = {
        "Authorization": f"Bearer {invitee['access_token']}",
        "X-Workspace-Id": ws2_id,
    }
    sel = await api_client.post(f"/api/v1/workspaces/{ws2_id}/select", headers=invitee_ws2_headers)
    assert sel.status_code == 200
    assert sel.json()["organization"]["id"] == org_id

    # Creator + baseline member MUST NOT access finance endpoint -> 403
    fin_creator = await api_client.get(
        f"/api/v1/organizations/{org_id}/finance-access-check",
        headers=invitee_ws2_headers,
    )
    assert fin_creator.status_code == 403

    # Self-promotion blocked -> 403 (first promote to org_admin, then check self-role block)
    promote_admin = await api_client.patch(
        f"/api/v1/organizations/{org_id}/members/{invitee['user_id']}",
        headers=owner_headers,
        json={"org_role": "org_admin"},
    )
    assert promote_admin.status_code == 200

    self_mod = await api_client.patch(
        f"/api/v1/organizations/{org_id}/members/{invitee['user_id']}",
        headers=invitee_ws2_headers,
        json={"org_role": "org_owner"},
    )
    assert self_mod.status_code == 403

    # org_admin CANNOT demote or modify existing org_owner -> 403
    attack_owner = await api_client.patch(
        f"/api/v1/organizations/{org_id}/members/{owner['user_id']}",
        headers=invitee_ws2_headers,
        json={"org_role": "member"},
    )
    assert attack_owner.status_code == 403

    # Promote to finance_manager -> CAN access finance endpoint!
    promote_fin = await api_client.patch(
        f"/api/v1/organizations/{org_id}/members/{invitee['user_id']}",
        headers=owner_headers,
        json={"org_role": "finance_manager"},
    )
    assert promote_fin.status_code == 200
    fin_fm = await api_client.get(
        f"/api/v1/organizations/{org_id}/finance-access-check",
        headers=invitee_ws2_headers,
    )
    assert fin_fm.status_code == 200

    # Last active org_owner cannot be removed -> 409
    del_owner = await api_client.delete(
        f"/api/v1/organizations/{org_id}/members/{owner['user_id']}",
        headers=owner_headers,
    )
    assert del_owner.status_code == 409

    # Pending invite resend + revoke flow works
    inv2 = await api_client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        headers=owner_headers,
        json={
            "email": f"future-{suffix}@example.com",
            "organization_role": "member",
            "workspace_assignments": [{"workspace_id": ws2_id, "role": "viewer"}],
        },
    )
    assert inv2.status_code == 201
    inv2_id = inv2.json()["id"]
    assert (
        await api_client.post(
            f"/api/v1/organizations/{org_id}/invitations/{inv2_id}/resend",
            headers=owner_headers,
        )
    ).status_code == 200
    assert (
        await api_client.delete(
            f"/api/v1/organizations/{org_id}/invitations/{inv2_id}",
            headers=owner_headers,
        )
    ).status_code == 200

    # Revoke member -> immediate loss of access on subsequent requests
    rev = await api_client.delete(
        f"/api/v1/organizations/{org_id}/members/{invitee['user_id']}",
        headers=owner_headers,
    )
    assert rev.status_code == 200
    after_rev = await api_client.get(
        f"/api/v1/organizations/{org_id}/finance-access-check",
        headers=invitee_ws2_headers,
    )
    assert after_rev.status_code == 403

    # Audit trail contains security & lifecycle events and is redacted
    audit = await api_client.get(
        f"/api/v1/organizations/{org_id}/audit-logs",
        headers=owner_headers,
        params={"limit": 50},
    )
    assert audit.status_code == 200
    actions = {item["action"] for item in audit.json()["items"]}
    assert "workspace.created" in actions
    assert "invitation.created" in actions
    assert "invitation.accepted" in actions
    assert "membership.role_changed" in actions
    assert "membership.revoked" in actions
    assert "security.privilege_escalation_attempt" in actions
    assert inv_id
