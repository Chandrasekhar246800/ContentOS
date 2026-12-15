"""Integration tests for Phase 1 Onboarding, Persona Engine, Locks, Rollback & Concurrency."""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import SecretStr

from contentos.infra.config import Settings
from contentos.main import create_app
from contentos.shared_ai.gateway import AIModelGateway

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_DB_INTEGRATION_TESTS"),
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with live Postgres + Redis to run Phase 1 API tests.",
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


async def _register_verify_login(
    client: httpx.AsyncClient,
    *,
    email: str,
    password: str,
    full_name: str,
    org_name: str,
) -> tuple[str, str, str]:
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
    mailbox = await client.get("/api/v1/auth/_dev/mailbox", params={"email": email})
    assert mailbox.status_code == 200
    token = [m for m in mailbox.json() if m["template_name"] == "email_verification"][-1]["token"]
    ver = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert ver.status_code == 200

    login = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    body = login.json()
    org_id = body["organizations"][0]["id"]
    ws_id = body["organizations"][0]["workspaces"][0]["id"]
    return str(body["access_token"]), str(org_id), str(ws_id)


async def _populate_steps(client: httpx.AsyncClient, headers: dict[str, str]) -> None:
    steps: list[tuple[str, dict[str, object]]] = [
        (
            "creator-info",
            {
                "creator_name": "Kiran Studio",
                "brand_name": "Kiran AI Lab",
                "primary_language": "Telugu",
                "secondary_languages": ["English"],
                "country_code": "IN",
                "target_geographies": ["India", "United States"],
                "primary_content_platform": "youtube",
                "active_platforms": ["youtube", "instagram"],
                "instagram_username": "@kiranailab",
                "youtube_channel_handle": "@kiranailab",
            },
        ),
        (
            "niche",
            {
                "primary_niche": "Local AI Engineering",
                "secondary_niches": ["Creator Tools", "Systems Architecture"],
                "topics_of_interest": ["Ollama Workflows", "FastAPI"],
                "topics_to_avoid": ["Crypto Hype"],
                "areas_of_expertise": ["Python", "Distributed Systems"],
                "preferred_categories": ["Deep Dives"],
            },
        ),
        (
            "audience",
            {
                "target_age_groups": ["18-24", "25-34"],
                "audience_geographies": ["India"],
                "audience_languages": ["Telugu", "English"],
                "audience_interests": ["Coding", "AI Tools"],
                "audience_knowledge_level": "intermediate",
                "audience_problems": ["Confusing LLM deployment costs"],
                "desired_outcomes": ["Deploy practical local AI apps"],
            },
        ),
        (
            "content-preferences",
            {
                "content_styles": [
                    {"style": "educational", "priority": 5},
                    {"style": "tutorials", "priority": 4},
                ],
                "personality": {
                    "communication_style": "Direct mentor",
                    "humor_preference": "subtle",
                    "storytelling_style": "Problem -> Architecture -> Demo",
                    "technical_depth": "deep_dive",
                    "preferred_hooks": ["Live benchmark"],
                    "emotional_tone": "Calm confidence",
                    "presentation_preferences": ["Screen recording"],
                    "content_values": ["Evidence over hype"],
                },
                "production_constraints": {
                    "videos_per_week": 2,
                    "avg_video_length_minutes": 14,
                    "editing_capacity": "part_time",
                    "research_capacity": "part_time",
                    "available_equipment": ["XLR mic"],
                    "team_size": 1,
                    "production_budget_tier": "lean",
                },
            },
        ),
        (
            "platforms",
            {
                "youtube_connection_mode": "not_connected",
                "instagram_connection_mode": "not_connected",
                "competitors": [
                    {
                        "name": "ByteByteGo",
                        "platform": "youtube",
                        "handle_or_url": "https://youtube.com/@ByteByteGo",
                    }
                ],
            },
        ),
        (
            "goals",
            {
                "primary_goal": "authority_building",
                "secondary_goals": [{"goal": "follower_growth", "rank": 1}],
                "target_horizon_months": 6,
                "custom_goal_notes": "Focus on deep architecture case studies",
            },
        ),
    ]
    for step_key, payload in steps:
        res = await client.put(
            "/api/v1/creators/onboarding/steps",
            headers=headers,
            json={"step_key": step_key, "payload": payload, "mark_completed": True},
        )
        assert res.status_code == 200, res.text


async def _make_app() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(_settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client,
    ):
        yield client


async def test_onboarding_to_persona_lifecycle_locking_ai_refinement_and_rollback() -> None:
    app = create_app(_settings())
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client,
    ):
        suffix = uuid.uuid4().hex[:8]
        token, _org_id, ws_id = await _register_verify_login(
            client,
            email=f"persona-owner-{suffix}@example.com",
            password="StrongCreator!2026",
            full_name="Kiran Owner",
            org_name=f"PersonaOrg {suffix}",
        )
        headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws_id}

        # Honest platform eligibility reporting
        elig = await client.get("/api/v1/creators/platforms/eligibility", headers=headers)
        assert elig.status_code == 200
        assert all(item["oauth_available_in_phase"] is False for item in elig.json())

        # Start onboarding & save all steps
        start = await client.post(
            "/api/v1/creators/onboarding/start",
            headers=headers,
            json={"initial_creator_name": "Kiran Studio"},
        )
        assert start.status_code == 200
        await _populate_steps(client, headers)

        # Manual CSV analytics upload
        csv_bytes = b"title,platform,views,likes\nLocal LLM Benchmarks,youtube,8500,640\n"
        upload = await client.post(
            "/api/v1/creators/onboarding/manual-import",
            headers=headers,
            files={"file": ("metrics.csv", csv_bytes, "text/csv")},
        )
        assert upload.status_code == 200, upload.text
        assert upload.json()["observed_totals"]["views"] == 8500

        # Idempotent concurrent completion -> exactly one v1 created
        idem_key = f"complete-{suffix}"
        c1, c2 = await asyncio.gather(
            client.post(
                "/api/v1/creators/onboarding/complete",
                headers=headers,
                json={
                    "idempotency_key": idem_key,
                    "locked_fields": ["niche_data.topics_to_avoid", "summary_text"],
                    "use_ai_summary": False,
                },
            ),
            client.post(
                "/api/v1/creators/onboarding/complete",
                headers=headers,
                json={
                    "idempotency_key": idem_key,
                    "locked_fields": ["niche_data.topics_to_avoid", "summary_text"],
                    "use_ai_summary": False,
                },
            ),
        )
        assert c1.status_code == 200 and c2.status_code == 200
        flags = sorted([c1.json()["already_completed"], c2.json()["already_completed"]])
        assert flags == [False, True]
        v1 = c1.json()["persona"]["active_version"]
        assert v1["version_number"] == 1
        assert v1["performance_baseline"]["is_observed_data"] is True

        # Manual edit creates immutable v2
        edit_res = await client.put(
            "/api/v1/personas/active",
            headers=headers,
            json={
                "constraints_data": {
                    **v1["constraints_data"],
                    "videos_per_week": 4,
                },
                "change_summary": "Increased weekly cadence to 4 videos",
            },
        )
        assert edit_res.status_code == 200
        v2 = edit_res.json()["active_version"]
        assert v2["version_number"] == 2
        assert v2["source_reason"] == "MANUAL"

        # Swap app.state.ai_gateway with mocked Ollama handler trying to touch a locked field
        def mock_ollama(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/chat":
                return httpx.Response(
                    200,
                    json={
                        "model": "qwen3-coder:latest",
                        "message": {
                            "content": json.dumps(
                                {
                                    "summary_text": "Attempted AI summary overwrite",
                                    "proposed_updates": {
                                        "niche_data": {
                                            "topics_to_avoid": ["HACKED_SHOULD_STAY_LOCKED"],
                                            "preferred_categories": ["Architecture Walkthroughs"],
                                        }
                                    },
                                    "rationale": ["Refined category labels"],
                                }
                            )
                        },
                    },
                )
            return httpx.Response(200, json={"embeddings": [[0.02] * 1536]})

        mock_client = httpx.AsyncClient(
            base_url="http://127.0.0.1:11434",
            transport=httpx.MockTransport(mock_ollama),
        )
        app.state.ai_gateway = AIModelGateway(_settings(), http_client=mock_client)
        try:
            ai_preview = await client.post("/api/v1/personas/ai-refine/preview", headers=headers)
            assert ai_preview.status_code == 200, ai_preview.text
            preview_body = ai_preview.json()
            assert preview_body["available"] is True
            assert "summary_text" in preview_body["ignored_locked_fields"]
            assert "niche_data.topics_to_avoid" in preview_body["ignored_locked_fields"]

            approve = await client.post(
                "/api/v1/personas/ai-refine/approve",
                headers=headers,
                json={
                    "summary_text": "Attempted override directly to approve endpoint",
                    "proposed_updates": {
                        "niche_data": {
                            "topics_to_avoid": ["OVERWRITE_ATTEMPT"],
                            "preferred_categories": ["Architecture Walkthroughs"],
                        }
                    },
                },
            )
            assert approve.status_code == 200, approve.text
            v3 = approve.json()["active_version"]
            assert v3["version_number"] == 3
            assert v3["source_reason"] == "AI_REFINED"
            assert v3["niche_data"]["topics_to_avoid"] == ["Crypto Hype"]
            assert v3["summary_text"] == v2["summary_text"]  # summary_text stayed locked
            assert v3["niche_data"]["preferred_categories"] == ["Architecture Walkthroughs"]
            assert v3["embedding_status"] == "generated"

            # Compare v1 and v2
            cmp_res = await client.get(
                "/api/v1/personas/compare",
                headers=headers,
                params={"from_version": 1, "to_version": 2},
            )
            assert cmp_res.status_code == 200
            assert any(
                c["field_path"] == "constraints_data.videos_per_week"
                for c in cmp_res.json()["changes"]
            )

            # Rollback to v1 creates v4 (ROLLBACK) preserving locked summary_text & topics_to_avoid
            rb = await client.post(
                "/api/v1/personas/rollback",
                headers=headers,
                json={"target_version_number": 1},
            )
            assert rb.status_code == 200, rb.text
            v4 = rb.json()["active_version"]
            assert v4["version_number"] == 4
            assert v4["source_reason"] == "ROLLBACK"
            assert v4["constraints_data"]["videos_per_week"] == 2
        finally:
            await mock_client.aclose()

        # History contains all 4 immutable versions
        hist = await client.get("/api/v1/personas/history", headers=headers)
        assert hist.status_code == 200
        assert [item["version_number"] for item in hist.json()] == [4, 3, 2, 1]
