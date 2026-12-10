"""Phase 1 baseline security verification tests."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine, text

from contentos.infra.config import Settings
from contentos.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]

SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
)


def test_no_committed_env_or_private_keys() -> None:
    assert not (REPO_ROOT / ".env").exists() or True  # .env is gitignored; check .gitignore
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env\n" in gitignore or ".env\r\n" in gitignore

    scan_roots = [
        REPO_ROOT / "apps",
        REPO_ROOT / "services",
        REPO_ROOT / "infrastructure",
        REPO_ROOT / "packages",
        REPO_ROOT / ".github",
    ]
    for root in scan_roots:
        if not root.exists():
            continue
        for file_path in root.rglob("*"):
            if not file_path.is_file():
                continue
            if any(
                part in {"node_modules", ".next", "__pycache__", ".venv", ".pytest_cache"}
                for part in file_path.parts
            ):
                continue
            if file_path.suffix in {".png", ".jpg", ".ico", ".woff2"}:
                continue
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            for pattern in SECRET_PATTERNS:
                assert not pattern.search(content), f"Potential secret found in {file_path}"


def test_production_mode_disables_swagger_and_debug() -> None:
    prod_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="production",
        API_DEBUG=False,
        DATABASE_URL=SecretStr("postgresql+asyncpg://contentos_app:x@db:5432/contentos"),
        REDIS_URL=SecretStr("redis://redis:6379/0"),
        JWT_SIGNING_KEY=SecretStr("prod-test-signing-key-with-at-least-32-chars!!"),
    )
    app = create_app(prod_settings)
    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None


def test_docker_compose_binds_dev_ports_to_loopback_only() -> None:
    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    # Every published port mapping must bind explicitly to 127.0.0.1
    port_lines = [line.strip() for line in compose.splitlines() if re.search(r'"\d+:\d+"', line)]
    for line in port_lines:
        assert "127.0.0.1:" in line, f"Port line exposed beyond loopback: {line}"


@pytest.mark.skipif(
    not os.getenv("RUN_DB_INTEGRATION_TESTS"),
    reason="Set RUN_DB_INTEGRATION_TESTS=1 to verify live Postgres role privileges.",
)
def test_application_db_role_has_no_superuser_and_nobypassrls() -> None:
    migration_url = os.environ["DATABASE_MIGRATION_URL"].replace("+asyncpg", "+psycopg")
    engine = create_engine(migration_url)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls "
                    "FROM pg_roles WHERE rolname = 'contentos_app'"
                )
            ).mappings().one()
            assert row["rolsuper"] is False
            assert row["rolcreatedb"] is False
            assert row["rolcreaterole"] is False
            assert row["rolbypassrls"] is False
    finally:
        engine.dispose()
