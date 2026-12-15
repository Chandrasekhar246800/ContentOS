"""End-to-end Playwright journeys 1-12 for Phase 1 Creator Onboarding & Persona Engine."""

from __future__ import annotations

import os
import re
import tempfile
import uuid
from pathlib import Path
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
    raise RuntimeError("No Chromium/Chrome/Edge browser executable: " + "; ".join(launch_errors))


def _fetch_verification_token(email: str) -> str:
    resp = httpx.get(f"{API_URL}/api/v1/auth/_dev/mailbox", params={"email": email}, timeout=10.0)
    resp.raise_for_status()
    matches = [item for item in resp.json() if item["template_name"] == "email_verification"]
    assert matches
    return str(matches[-1]["token"])


def _register_and_login_in_page(
    page: Any, *, email: str, full_name: str, org_name: str, password: str
) -> None:
    page.goto(f"{WEB_URL}/register")
    page.get_by_label("Full name").fill(full_name)
    page.get_by_label("Email").fill(email)
    page.get_by_label("Organization / Studio name (optional)").fill(org_name)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_label("Confirm password").fill(password)
    page.get_by_role("checkbox").check()
    page.get_by_role("button", name="Create account").click()
    page.get_by_text("Account created").wait_for(timeout=15000)

    token = _fetch_verification_token(email)
    page.goto(f"{WEB_URL}/verify-email?token={token}")
    page.get_by_text("Email verified successfully.").wait_for(timeout=15000)

    page.goto(f"{WEB_URL}/login")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()
    page.wait_for_url(f"{WEB_URL}/app**", timeout=15000)


def test_phase1_onboarding_and_persona_e2e_journeys_1_to_12() -> None:
    from playwright.sync_api import sync_playwright

    suffix = uuid.uuid4().hex[:8]
    pw_secret = "CreatorPhase1E2E!2026"
    email_a = f"creator-a-{suffix}@example.com"
    email_b = f"creator-b-{suffix}@example.com"

    with sync_playwright() as pw:
        browser = _launch_browser(pw)
        ctx_a = browser.new_context()
        page_a = ctx_a.new_page()

        # Journey 1-2: Register, start onboarding, save Creator Info + Niche, reload & resume
        _register_and_login_in_page(
            page_a,
            email=email_a,
            full_name="Aarav Nair",
            org_name=f"Nightclub A {suffix}",
            password=pw_secret,
        )

        page_a.get_by_role(
            "link", name=re.compile(r"Start Onboarding|Creator Onboarding", re.I)
        ).first.click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/welcome**")
        page_a.get_by_role("button", name="Start Setup").click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/creator-info**")

        page_a.get_by_label("Creator Name *").fill("Aarav Tech Lab")
        page_a.get_by_label("Primary Content Language *").fill("Telugu")
        page_a.get_by_role("button", name="Save & Continue").click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/niche**")

        page_a.get_by_label("Primary Niche *").fill("Local AI & Developer Systems")
        page_a.get_by_label("Topics of Interest *").fill("Ollama Workflows")
        page_a.get_by_label("Topics of Interest *").press("Enter")
        page_a.get_by_label("Topics to Avoid (Hard AI Exclusions)").fill("Crypto Hype")
        page_a.get_by_label("Topics to Avoid (Hard AI Exclusions)").press("Enter")
        page_a.get_by_label("Areas of Expertise *").fill("FastAPI & Next.js")
        page_a.get_by_label("Areas of Expertise *").press("Enter")
        page_a.get_by_role("button", name="Save & Continue").click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/audience**")

        # Reload browser to verify persistent server-side resume
        page_a.goto(f"{WEB_URL}/onboarding/welcome")
        page_a.get_by_role("button", name=re.compile(r"Resume Onboarding", re.I)).click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/audience**")

        # Journey 3: Complete remaining categories including CSV upload & Competitors
        page_a.get_by_label("Audience Interests *").fill("AI Architecture")
        page_a.get_by_label("Audience Interests *").press("Enter")
        page_a.get_by_label("Key Audience Problems *").fill("Expensive cloud APIs")
        page_a.get_by_label("Key Audience Problems *").press("Enter")
        page_a.get_by_label("Desired Audience Outcomes *").fill("Run local AI reliably")
        page_a.get_by_label("Desired Audience Outcomes *").press("Enter")
        page_a.get_by_role("button", name="Save & Continue").click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/content-preferences**")

        page_a.get_by_role("button", name="Save & Continue").click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/platforms**")

        # Upload sample CSV file safely
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as tmp:
            tmp.write("title,platform,views,likes\nLocal Ollama Benchmarks,youtube,9400,720\n")
            csv_path = tmp.name
        try:
            page_a.get_by_label("Upload CSV or JSON analytics").set_input_files(csv_path)
            page_a.get_by_text("Observed Baseline Imported:").wait_for()
        finally:
            Path(csv_path).unlink(missing_ok=True)

        page_a.get_by_label("Inspiration creator name").fill("Fireship")
        page_a.get_by_label("Inspiration handle or URL").fill("@Fireship")
        page_a.get_by_role("button", name="Add", exact=True).click()
        page_a.get_by_role("button", name="Save & Continue").click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/goals**")

        page_a.get_by_role("button", name="Save & Review Persona").click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/persona-review**")

        # Journey 4: Lock summary on review & Activate Persona v1
        page_a.get_by_role("button", name=re.compile(r"Lock Summary", re.I)).click()
        page_a.get_by_role("button", name=re.compile(r"Approve and Activate Persona", re.I)).click()
        page_a.wait_for_url(f"{WEB_URL}/onboarding/complete**")
        page_a.get_by_text("Active Persona v1 (ONBOARDING)").wait_for()

        # Journey 5-10: Overview, AI Refine fallback, Edit -> v2, Compare & Rollback -> v3
        page_a.get_by_role("link", name=re.compile(r"Manage Persona & Locks", re.I)).click()
        page_a.wait_for_url(f"{WEB_URL}/app/persona**")
        page_a.get_by_text("Active Persona v1").wait_for()

        # Trigger AI Refinement Preview (graceful local-only degraded fallback when Ollama offline)
        page_a.get_by_role("button", name=re.compile(r"AI Refine Preview", re.I)).click()
        page_a.get_by_text(re.compile(r"Local Ollama Refinement Preview", re.I)).wait_for()
        page_a.get_by_role("button", name="Close").click()

        # Edit persona -> creates v2
        page_a.get_by_role("link", name=re.compile(r"Edit Persona", re.I)).click()
        page_a.wait_for_url(f"{WEB_URL}/app/persona/edit**")
        page_a.get_by_label("Videos per Week").fill("4")
        page_a.get_by_label("Change Summary Note").fill("Doubled weekly cadence")
        page_a.get_by_role("button", name=re.compile(r"Save as New Persona Version", re.I)).click()
        page_a.wait_for_url(f"{WEB_URL}/app/persona**")
        page_a.get_by_text("Active Persona v2").wait_for()

        # Version history compare + rollback -> creates v3
        page_a.get_by_role("link", name=re.compile(r"Version History", re.I)).click()
        page_a.wait_for_url(f"{WEB_URL}/app/persona/history**")
        page_a.get_by_text("constraints_data.videos_per_week").wait_for()
        page_a.get_by_role("button", name=re.compile(r"Restore v1", re.I)).click()
        page_a.get_by_role("button", name=re.compile(r"Confirm Restore v1", re.I)).click()
        page_a.get_by_text(re.compile(r"Created new Persona v3 from rollback", re.I)).wait_for()

        # Journey 12: Reload persists active v3 persona
        page_a.reload()
        page_a.get_by_text("Version v3").wait_for()

        # Journey 11: Second tenant in isolated browser context does NOT see Tenant A's persona
        ctx_b = browser.new_context()
        page_b = ctx_b.new_page()
        _register_and_login_in_page(
            page_b,
            email=email_b,
            full_name="Tenant B Creator",
            org_name=f"Nightclub B {suffix}",
            password=pw_secret,
        )
        page_b.goto(f"{WEB_URL}/app/persona")
        page_b.get_by_text("No Active Persona Yet").wait_for()

        ctx_a.close()
        ctx_b.close()
        browser.close()
