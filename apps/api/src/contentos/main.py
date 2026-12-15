"""FastAPI application factory, lifespan management, and health/readiness endpoints."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

import structlog
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from contentos import __version__
from contentos.api.v1.router import api_v1_router
from contentos.infra.config import Settings, get_settings
from contentos.infra.db import (
    build_async_engine,
    build_session_factory,
    check_database_readiness,
)
from contentos.infra.email import DevMailboxEmailSender, DisabledProductionEmailSender, EmailSender
from contentos.infra.errors import register_exception_handlers
from contentos.infra.logging import configure_logging
from contentos.infra.middleware import CorrelationIdMiddleware
from contentos.infra.redis_client import build_redis_client, check_redis_readiness
from contentos.shared_ai.gateway import AIModelGateway

logger = structlog.get_logger("contentos.app")


class HealthResponse(BaseModel):
    """Liveness response payload."""

    status: Literal["ok"]
    service: str
    version: str


class DependencyStatuses(BaseModel):
    """Sanitized dependency statuses (never expose credentials or connection strings)."""

    database: Literal["ok", "unavailable"]
    pgvector: Literal["ok", "unavailable"]
    redis: Literal["ok", "unavailable"]


class ReadinessResponse(BaseModel):
    """Readiness response payload."""

    status: Literal["ready", "not_ready"]
    service: str
    dependencies: DependencyStatuses


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the ContentOS FastAPI application."""
    resolved_settings = settings or get_settings()

    configure_logging(
        service_name=resolved_settings.SERVICE_NAME,
        environment=resolved_settings.APP_ENV,
        log_level=resolved_settings.LOG_LEVEL,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = build_async_engine(resolved_settings)
        session_factory = build_session_factory(engine)
        redis_client = build_redis_client(resolved_settings)
        email_sender: EmailSender = (
            DevMailboxEmailSender(redis_client)
            if resolved_settings.APP_ENV in ("development", "test")
            else DisabledProductionEmailSender()
        )

        app.state.settings = resolved_settings
        app.state.db_engine = engine
        app.state.db_session_factory = session_factory
        app.state.redis_client = redis_client
        app.state.email_sender = email_sender
        ai_gateway = AIModelGateway(resolved_settings)
        app.state.ai_gateway = ai_gateway

        logger.info("api_startup_complete", environment=resolved_settings.APP_ENV)
        try:
            yield
        finally:
            await ai_gateway.aclose()
            await redis_client.aclose()
            await engine.dispose()
            logger.info("api_shutdown_complete")

    application = FastAPI(
        title="ContentOS API",
        version=__version__,
        description=(
            "ContentOS Multi-Tenant Creator Intelligence & Revenue OS API (Phase 1 Foundation)"
        ),
        docs_url="/docs" if resolved_settings.APP_ENV != "production" else None,
        redoc_url="/redoc" if resolved_settings.APP_ENV != "production" else None,
        openapi_url="/openapi.json" if resolved_settings.APP_ENV != "production" else None,
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings

    application.add_middleware(CorrelationIdMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Accept",
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            "X-Organization-Id",
            "X-Requested-With",
            "X-Workspace-Id",
        ],
        expose_headers=["X-Correlation-ID"],
    )

    register_exception_handlers(application)

    @application.get("/healthz", response_model=HealthResponse, tags=["health"])
    async def healthz(request: Request) -> HealthResponse:
        """Process liveness endpoint."""
        app_settings: Settings = request.app.state.settings
        return HealthResponse(
            status="ok",
            service=app_settings.SERVICE_NAME,
            version=__version__,
        )

    @application.get(
        "/readyz",
        response_model=ReadinessResponse,
        tags=["health"],
        responses={503: {"model": ReadinessResponse}},
    )
    async def readyz(request: Request) -> JSONResponse:
        """Dependency readiness endpoint checking PostgreSQL, pgvector, and Redis."""
        app_settings: Settings = request.app.state.settings
        db_status: Literal["ok", "unavailable"] = "unavailable"
        pgvector_status: Literal["ok", "unavailable"] = "unavailable"
        redis_status: Literal["ok", "unavailable"] = "unavailable"

        try:
            db_ok, pgvector_ok = await check_database_readiness(request.app.state.db_engine)
            if db_ok:
                db_status = "ok"
            if pgvector_ok:
                pgvector_status = "ok"
        except Exception as exc:
            logger.warning("readiness_db_check_failed", error_type=type(exc).__name__)

        try:
            if await check_redis_readiness(request.app.state.redis_client):
                redis_status = "ok"
        except Exception as exc:
            logger.warning("readiness_redis_check_failed", error_type=type(exc).__name__)

        all_ready = db_status == "ok" and pgvector_status == "ok" and redis_status == "ok"
        payload = ReadinessResponse(
            status="ready" if all_ready else "not_ready",
            service=app_settings.SERVICE_NAME,
            dependencies=DependencyStatuses(
                database=db_status,
                pgvector=pgvector_status,
                redis=redis_status,
            ),
        )
        return JSONResponse(
            status_code=status.HTTP_200_OK if all_ready else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    application.include_router(api_v1_router)
    return application


def __getattr__(name: str) -> Any:
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
