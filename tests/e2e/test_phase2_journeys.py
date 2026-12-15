"""End-to-end Playwright browser journeys A-F against live Docker Next.js + FastAPI stack."""

from __future__ import annotations

import os
import uuid
from typing import Any

import httpx
import pytest

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_E2E_TESTS"),
    reason="Set RUN_E2E_TESTS=1 against live Docker stack (3000 & 8000) to run Playwright E2E.",
)

WEB_URL = os.getenv("E2E_WEB_URL", "http://localhost:3000").rstrip("/")
API_URL = os.getenv("E2E_API_URL", "http://localhost:8000").rstrip("/")


def _launch_browser(pw: Any) -> Any:
    launch_errors: list[str] = []
    launch_args = ["--host-resolver-rules=MAP localhost 127.0.0.1"]
    for candidate in ("chrome", "msedge", None):
        try:
            kwargs: dict[str, Any] = {"headless": True, "args": launch_args}
            if candidate:
                kwargs["channel"] = candidate
            return pw.chromium.launch(**kwargs)
        except Exception as exc:
            launch_errors.append(f"{candidate or 'chromium'}: {exc}")
    raise RuntimeError(
        "No Chromium/Chrome/Edge browser executable available for Playwright: "
        + "; ".join(launch_errors)
    )


def _fetch_mailbox_token(email: str, template_name: str) -> str:
    resp = httpx.get(f"{API_URL}/api/v1/auth/_dev/mailbox", params={"email": email}, timeout=10.0)
    resp.raise_for_status()
    matches = [item for item in resp.json() if item["template_name"] == template_name]
    assert matches, f"No '{template_name}' email captured for {email}"
    return str(matches[-1]["token"])


def test_phase2_browser_journeys_a_through_f() -> None:
    from playwright.sync_api import sync_playwright

    suffix = uuid.uuid4().hex[:8]
    owner_email = f"e2e-owner-{suffix}@example.com"
    member_email = f"e2e-member-{suffix}@example.com"
    pw_initial = "CreatorE2E!2026"
    pw_reset = "CreatorResetE2E!2026"

    with sync_playwright() as pw:
        browser = _launch_browser(pw)
        try:
            owner_ctx = browser.new_context()
            page = owner_ctx.new_page()

            # -----------------------------------------------------------------
            # Journey A: Registration -> Verification -> Login -> Reload Persist
            # -----------------------------------------------------------------
            page.goto(f"{WEB_URL}/register")
            page.get_by_label("Full name").fill("E2E Owner")
            page.get_by_label("Email").fill(owner_email)
            page.get_by_label("Organization / Studio name (optional)").fill(
                f"Nightclub E2E {suffix}"
            )
            page.get_by_label("Password", exact=True).fill(pw_initial)
            page.get_by_label("Confirm password").fill(pw_initial)
            page.get_by_role("checkbox").check()
            page.get_by_role("button", name="Create account").click()
            page.get_by_text("Account created").wait_for(timeout=15000)

            verify_token = _fetch_mailbox_token(owner_email, "email_verification")
            page.goto(f"{WEB_URL}/verify-email?token={verify_token}")
            page.get_by_text("Email verified successfully.").wait_for(timeout=15000)

            page.goto(f"{WEB_URL}/login")
            page.get_by_label("Email").fill(owner_email)
            page.get_by_label("Password", exact=True).fill(pw_initial)
            page.get_by_role("button", name="Sign in").click()
            page.wait_for_url(f"{WEB_URL}/app**", timeout=15000)
            page.get_by_role("heading", name="Workspace Overview").wait_for(timeout=15000)

            # Assert ZERO tokens stored in browser localStorage or sessionStorage
            storage_len = page.evaluate(
                "() => window.localStorage.length + window.sessionStorage.length"
            )
            assert storage_len == 0

            # Full page reload must restore session cleanly via HttpOnly refresh cookie
            page.reload()
            page.get_by_role("heading", name="Workspace Overview").wait_for(timeout=15000)

            # -----------------------------------------------------------------
            # Journey B: Org Update -> Workspace Creation -> Switcher Selection
            # -----------------------------------------------------------------
            page.get_by_role("link", name="Organization", exact=True).click()
            page.wait_for_url(f"{WEB_URL}/app/account/organization**", timeout=15000)
            page.get_by_label("New Workspace Name").fill("Telugu Tech")
            page.get_by_role("button", name="Create Workspace").click()
            page.locator("main").get_by_text("Telugu Tech").wait_for(timeout=15000)

            ws_select = page.get_by_label("Workspace switcher")
            ws_options = ws_select.locator("option").all_text_contents()
            telugu_opt = [opt for opt in ws_options if "Telugu Tech" in opt]
            assert telugu_opt, f"Expected Telugu Tech in options: {ws_options}"
            ws_select.select_option(label=telugu_opt[0])

            page.get_by_role("link", name="Dashboard", exact=True).click()
            page.wait_for_url(f"{WEB_URL}/app", timeout=15000)
            page.locator("main").get_by_text("Telugu Tech").wait_for(timeout=15000)

            # -----------------------------------------------------------------
            # Journey C: Team Invitation -> Separate Browser Context Acceptance
            # -----------------------------------------------------------------
            page.get_by_role("link", name="Team Members", exact=True).click()
            page.wait_for_url(f"{WEB_URL}/app/account/team**", timeout=15000)
            page.get_by_role("button", name="Invite Member").click()
            page.locator("#invite_email").fill(member_email)
            page.locator("#invite_org_role").select_option("member")
            page.get_by_role("button", name="Send Invitation").click()
            page.get_by_text("Invitation created.").wait_for(timeout=15000)

            invite_token = _fetch_mailbox_token(member_email, "team_invitation")

            member_ctx = browser.new_context()
            member_page = member_ctx.new_page()
            member_page.goto(f"{WEB_URL}/register")
            member_page.get_by_label("Full name").fill("E2E Member")
            member_page.get_by_label("Email").fill(member_email)
            member_page.get_by_label("Password", exact=True).fill(pw_initial)
            member_page.get_by_label("Confirm password").fill(pw_initial)
            member_page.get_by_role("checkbox").check()
            member_page.get_by_role("button", name="Create account").click()
            member_page.get_by_text("Account created").wait_for(timeout=15000)

            m_verify_token = _fetch_mailbox_token(member_email, "email_verification")
            member_page.goto(f"{WEB_URL}/verify-email?token={m_verify_token}")
            member_page.get_by_text("Email verified successfully.").wait_for(timeout=15000)

            member_page.goto(f"{WEB_URL}/login")
            member_page.get_by_label("Email").fill(member_email)
            member_page.get_by_label("Password", exact=True).fill(pw_initial)
            member_page.get_by_role("button", name="Sign in").click()
            member_page.wait_for_url(f"{WEB_URL}/app**", timeout=15000)

            member_page.goto(f"{WEB_URL}/invitations/accept?token={invite_token}")
            member_page.get_by_role("button", name="Accept Invitation").click()
            member_page.get_by_text("Invitation accepted").wait_for(timeout=15000)
            member_page.get_by_role("button", name="Go to Workspace").click()
            member_page.wait_for_url(f"{WEB_URL}/app**", timeout=15000)
            member_page.get_by_role("heading", name="Workspace Overview").wait_for(timeout=15000)

            org_options = (
                member_page.get_by_label("Organization switcher")
                .locator("option")
                .all_text_contents()
            )
            assert any("Nightclub E2E" in opt for opt in org_options), (
                f"Expected Nightclub E2E in org options: {org_options}"
            )

            # -----------------------------------------------------------------
            # Journey D: Role Change & Revocation -> Immediate Loss of Access
            # -----------------------------------------------------------------
            page.reload()
            page.get_by_text(member_email).first.wait_for(timeout=15000)
            member_row = page.locator("tr", has_text=member_email)
            member_row.locator("select").select_option("finance_manager")
            page.get_by_text("Member role updated.").wait_for(timeout=15000)
            member_row.get_by_role("button", name="Remove").click()
            page.get_by_text("Member access revoked.").wait_for(timeout=15000)

            member_page.reload()
            member_page.get_by_role("heading", name="Workspace Overview").wait_for(timeout=15000)
            member_orgs_after = (
                member_page.get_by_label("Organization switcher")
                .locator("option")
                .all_text_contents()
            )
            assert not any("Nightclub E2E" in opt for opt in member_orgs_after)
            member_ctx.close()

            # -----------------------------------------------------------------
            # Journey F (via Security UI): Active Sessions, Audit Log, Revoke All
            # -----------------------------------------------------------------
            page.get_by_role("link", name="Security", exact=True).click()
            page.wait_for_url(f"{WEB_URL}/app/account/security**", timeout=15000)
            page.get_by_text("Organization Audit Log").wait_for(timeout=15000)
            page.get_by_role("button", name="Revoke All Sessions").click()
            page.wait_for_url(f"{WEB_URL}/login**", timeout=15000)

            # -----------------------------------------------------------------
            # Journey E: Forgot Password -> Reset Password -> Sign in New Pw
            # -----------------------------------------------------------------
            page.goto(f"{WEB_URL}/forgot-password")
            page.get_by_label("Email").fill(owner_email)
            page.get_by_role("button", name="Send reset instructions").click()
            page.get_by_text("password reset instructions have been sent").wait_for(timeout=15000)

            reset_token = _fetch_mailbox_token(owner_email, "password_reset")
            page.goto(f"{WEB_URL}/reset-password?token={reset_token}")
            page.get_by_label("New password", exact=True).fill(pw_reset)
            page.get_by_label("Confirm new password").fill(pw_reset)
            page.get_by_role("button", name="Reset password").click()
            page.get_by_text("Password reset successful").wait_for(timeout=15000)

            page.goto(f"{WEB_URL}/login")
            page.get_by_label("Email").fill(owner_email)
            page.get_by_label("Password", exact=True).fill(pw_reset)
            page.get_by_role("button", name="Sign in").click()
            page.wait_for_url(f"{WEB_URL}/app**", timeout=15000)
            page.get_by_role("heading", name="Workspace Overview").wait_for(timeout=15000)
            owner_ctx.close()
        finally:
            browser.close()
