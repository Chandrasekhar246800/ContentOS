"""Async SQLAlchemy 2.x database engine, session lifecycle, and readiness checks."""

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from contentos.infra.config import Settings


class Base(DeclarativeBase):
    """Declarative base for all ContentOS SQLAlchemy models."""


def build_async_engine(settings: Settings) -> AsyncEngine:
    """Create configured SQLAlchemy AsyncEngine."""
    return create_async_engine(
        settings.DATABASE_URL.get_secret_value(),
        pool_pre_ping=True,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        echo=settings.DB_ECHO,
    )


def build_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create async_sessionmaker bound to engine."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def get_db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Provide transactional session lifecycle with clean rollback/close."""
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_database_readiness(engine: AsyncEngine) -> tuple[bool, bool]:
    """Verify PostgreSQL connectivity and pgvector extension presence."""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
        result = await conn.execute(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
        )
        pgvector_enabled = bool(result.scalar())
        return True, pgvector_enabled
