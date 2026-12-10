"""Backend unit tests for config, FastAPI app, health/readiness, errors, logging, DB, Redis."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from contentos.infra.config import Settings
from contentos.infra.db import get_db_session
from contentos.infra.logging import REDACTED, configure_logging, redact_string, redact_value
from contentos.infra.redis_client import build_redis_client
from contentos.main import create_app


def _test_settings() -> Settings:
    return Settings(
        APP_ENV="test",
        DATABASE_URL=SecretStr("postgresql+asyncpg://contentos_app:test_pass@localhost:5432/contentos"),
        REDIS_URL=SecretStr("redis://localhost:6379/0"),
        API_DEBUG=False,
    )


def test_settings_missing_required_fields_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("REDIS_URL", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_empty_connection_url_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            DATABASE_URL=SecretStr("   "),
            REDIS_URL=SecretStr("redis://localhost:6379/0"),
        )


def test_settings_cors_and_secret_masking() -> None:
    s = _test_settings()
    assert s.cors_origin_list == ["http://localhost:3000", "http://127.0.0.1:3000"]
    assert "test_pass" not in repr(s)


def test_healthz_and_system_info_and_correlation_id() -> None:
    app = create_app(_test_settings())
    with TestClient(app) as client:
        resp = client.get("/healthz", headers={"X-Correlation-ID": "corr-123"})
        assert resp.status_code == 200
        assert resp.headers["X-Correlation-ID"] == "corr-123"
        assert resp.json() == {"status": "ok", "service": "contentos-api", "version": "0.1.0"}

        info = client.get("/api/v1/system/info")
        assert info.status_code == 200
        assert info.headers.get("X-Correlation-ID")
        data = info.json()
        assert data["api_version"] == "v1"
        assert data["planned_queues"] == [
            "ingestion",
            "analysis",
            "ai_eval",
            "analytics",
            "notifications",
            "finance_reminders",
        ]


def test_readyz_returns_200_when_dependencies_healthy() -> None:
    app = create_app(_test_settings())
    with (
        patch("contentos.main.check_database_readiness", new=AsyncMock(return_value=(True, True))),
        patch("contentos.main.check_redis_readiness", new=AsyncMock(return_value=True)),
        TestClient(app) as client,
    ):
        resp = client.get("/readyz")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ready"
        assert resp.json()["dependencies"] == {
            "database": "ok",
            "pgvector": "ok",
            "redis": "ok",
        }


def test_readyz_returns_503_without_leaking_credentials() -> None:
    app = create_app(_test_settings())
    with (
        patch(
            "contentos.main.check_database_readiness",
            new=AsyncMock(
                side_effect=RuntimeError(
                    "connection failed for postgresql+asyncpg://contentos_app:test_pass@localhost:5432/contentos"
                )
            ),
        ),
        patch("contentos.main.check_redis_readiness", new=AsyncMock(return_value=False)),
        TestClient(app) as client,
    ):
        resp = client.get("/readyz")
        assert resp.status_code == 503
        body_text = resp.text
        assert "test_pass" not in body_text
        assert "postgresql" not in body_text
        assert resp.json()["status"] == "not_ready"
        assert resp.json()["dependencies"] == {
            "database": "unavailable",
            "pgvector": "unavailable",
            "redis": "unavailable",
        }


def test_standardized_error_responses() -> None:
    app: FastAPI = create_app(_test_settings())

    @app.get("/_test/http-err")
    async def http_err() -> None:
        raise HTTPException(status_code=400, detail="Bad test input")

    @app.get("/_test/unhandled")
    async def unhandled() -> None:
        raise RuntimeError("secret-db-password-boom")

    with TestClient(app, raise_server_exceptions=False) as client:
        r_http = client.get("/_test/http-err", headers={"X-Correlation-ID": "c-err-1"})
        assert r_http.status_code == 400
        assert r_http.json() == {
            "error_code": "HTTP_400",
            "message": "Bad test input",
            "details": None,
            "correlation_id": "c-err-1",
        }

        r_500 = client.get("/_test/unhandled", headers={"X-Correlation-ID": "c-err-2"})
        assert r_500.status_code == 500
        assert "secret-db-password-boom" not in r_500.text
        assert r_500.json()["error_code"] == "INTERNAL_SERVER_ERROR"
        assert r_500.json()["correlation_id"] == "c-err-2"


def test_log_redaction_masks_sensitive_keys_and_urls(capsys: pytest.CaptureFixture[str]) -> None:
    assert redact_string("postgresql+asyncpg://user:supersecret@db:5432/app") == (
        "postgresql+asyncpg://user:***@db:5432/app"
    )
    assert REDACTED in redact_string("Bearer my.jwt.token")
    redacted_dict = redact_value(
        "payload",
        {
            "password": "p1",
            "api_key": "k1",
            "nested": {"access_token": "t1", "safe": "ok"},
        },
    )
    assert redacted_dict == {
        "password": REDACTED,
        "api_key": REDACTED,
        "nested": {"access_token": REDACTED, "safe": "ok"},
    }

    configure_logging(service_name="test-svc", environment="test", log_level="INFO")
    import structlog

    log = structlog.get_logger("test")
    log.info("auth_attempt", password="my-secret-password", dsn="redis://:redispass@redis:6379/0")
    captured = capsys.readouterr().out.strip().splitlines()[-1]
    parsed = json.loads(captured)
    assert parsed["password"] == REDACTED
    assert "my-secret-password" not in captured
    assert "redispass" not in captured
    assert parsed["service"] == "test-svc"
    assert parsed["environment"] == "test"
    logging.getLogger().handlers.clear()


@pytest.mark.asyncio
async def test_db_session_lifecycle_rolls_back_and_closes() -> None:
    mock_session = AsyncMock()
    mock_cm = MagicMock()
    mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
    mock_cm.__aexit__ = AsyncMock(return_value=False)
    session_factory = MagicMock(return_value=mock_cm)

    gen: AsyncIterator[Any] = get_db_session(session_factory)
    session = await anext(gen)
    assert session is mock_session

    with pytest.raises(RuntimeError):
        await gen.athrow(RuntimeError("boom"))

    mock_session.rollback.assert_awaited_once()
    mock_session.close.assert_awaited_once()


def test_build_redis_client_uses_settings() -> None:
    client = build_redis_client(_test_settings())
    assert client.connection_pool.connection_kwargs["host"] == "localhost"
    assert client.connection_pool.connection_kwargs["port"] == 6379
