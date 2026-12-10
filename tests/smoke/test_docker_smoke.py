"""Live Docker Compose / environment smoke tests (Phase 1 acceptance verification)."""

from __future__ import annotations

import os

import httpx
import pytest
from redis import Redis

from services.workers.celery_app import celery_app
from services.workers.tasks.foundation import ping_health

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_DOCKER_SMOKE_TESTS"),
    reason="Set RUN_DOCKER_SMOKE_TESTS=1 against a running stack to execute smoke tests.",
)


def test_http_endpoints_smoke() -> None:
    api_base = os.getenv("SMOKE_API_URL", "http://127.0.0.1:8000").rstrip("/")
    web_base = os.getenv("SMOKE_WEB_URL", "http://127.0.0.1:3000").rstrip("/")

    with httpx.Client(timeout=10.0) as client:
        web_res = client.get(f"{web_base}/")
        assert web_res.status_code == 200
        assert "ContentOS" in web_res.text

        health = client.get(f"{api_base}/healthz", headers={"X-Correlation-ID": "smoke-corr-1"})
        assert health.status_code == 200
        assert health.headers["X-Correlation-ID"] == "smoke-corr-1"
        assert health.json()["status"] == "ok"

        ready = client.get(f"{api_base}/readyz")
        assert ready.status_code == 200
        assert ready.json() == {
            "status": "ready",
            "service": "contentos-api",
            "dependencies": {
                "database": "ok",
                "pgvector": "ok",
                "redis": "ok",
            },
        }

        info = client.get(f"{api_base}/api/v1/system/info")
        assert info.status_code == 200
        assert info.json()["phase"] == "phase-1-foundation"


def test_redis_and_celery_worker_live_execution() -> None:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    r = Redis.from_url(redis_url, socket_connect_timeout=5)
    assert r.ping() is True

    # Inspect active workers
    insp = celery_app.control.inspect(timeout=5.0)
    pong = insp.ping()
    assert pong, "Expected at least one running Celery worker to answer ping"

    async_result = ping_health.apply_async(kwargs={"correlation_id": "smoke-task-1"})
    result = async_result.get(timeout=15)
    assert result["status"] == "pong"
    assert result["correlation_id"] == "smoke-task-1"
