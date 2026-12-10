"""Database integration tests verifying PostgreSQL, pgvector, roles, and Alembic migrations.

Executed against live PostgreSQL (e.g., Docker Compose Postgres or CI service container)
when DATABASE_URL / DATABASE_MIGRATION_URL are configured.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import text

from contentos.infra.config import Settings
from contentos.infra.db import (
    build_async_engine,
    build_session_factory,
    check_database_readiness,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
API_DIR = REPO_ROOT / "apps" / "api"

pytestmark = pytest.mark.skipif(
    not os.getenv("RUN_DB_INTEGRATION_TESTS"),
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with live Postgres to run DB integration tests.",
)


def _run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=API_DIR,
        capture_output=True,
        text=True,
        check=True,
    )


def test_alembic_upgrade_downgrade_reupgrade() -> None:
    up1 = _run_alembic("upgrade", "head")
    assert up1.returncode == 0

    down = _run_alembic("downgrade", "base")
    assert down.returncode == 0

    up2 = _run_alembic("upgrade", "head")
    assert up2.returncode == 0


@pytest.mark.asyncio
async def test_postgres_pgvector_and_transaction_rollback() -> None:
    db_url = os.environ["DATABASE_URL"]
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL=SecretStr(db_url),
        REDIS_URL=SecretStr(redis_url),
    )
    engine = build_async_engine(settings)
    factory = build_session_factory(engine)
    try:
        db_ok, pgvector_ok = await check_database_readiness(engine)
        assert db_ok is True
        assert pgvector_ok is True

        async with engine.connect() as conn:
            vec_res = await conn.execute(text("SELECT ('[1,2,3]'::vector)::text"))
            assert vec_res.scalar() == "[1,2,3]"

        async with factory() as session:
            await session.execute(
                text(
                    "INSERT INTO foundation_schema_info (phase, description) "
                    "VALUES ('rollback-probe', 'should roll back')"
                )
            )
            await session.rollback()

        async with engine.connect() as conn:
            count_res = await conn.execute(
                text(
                    "SELECT count(*) FROM foundation_schema_info WHERE phase = 'rollback-probe'"
                )
            )
            assert count_res.scalar() == 0
    finally:
        await engine.dispose()
