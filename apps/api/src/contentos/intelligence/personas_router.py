"""Persona Intelligence API endpoints (/api/v1/personas)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.permissions.rbac import Permission
from contentos.infra.rate_limiter import RateLimiter
from contentos.infra.tenant_context import TenantContext, get_db, require_permission
from contentos.intelligence.persona_service import (
    approve_ai_refinement,
    compare_persona_versions,
    edit_persona_create_version,
    get_active_persona,
    list_persona_history,
    lock_persona_fields,
    preview_onboarding_persona,
    request_ai_refinement_preview,
    rollback_persona_version,
    unlock_persona_fields,
)
from contentos.intelligence.schemas import (
    ActivePersonaResponse,
    AIRefinementPreviewResponse,
    ApproveAIRefinementRequest,
    EditPersonaRequest,
    LockFieldsRequest,
    PersonaCompareResponse,
    PersonaVersionSummaryResponse,
    RollbackPersonaRequest,
)
from contentos.shared_ai.gateway import AIModelGateway, OllamaHealthStatus

router = APIRouter(prefix="/personas", tags=["personas"])


def _get_gateway(request: Request) -> AIModelGateway:
    return request.app.state.ai_gateway  # type: ignore[no-any-return]


def _get_rate_limiter(request: Request) -> RateLimiter:
    redis_client: Redis = request.app.state.redis_client
    return RateLimiter(redis_client)


@router.get("/ai-status", response_model=OllamaHealthStatus)
async def get_local_ai_status(
    request: Request,
    _ctx: TenantContext = Depends(require_permission(Permission.PERSONA_READ)),
) -> OllamaHealthStatus:
    """Inspect local Ollama daemon availability without leaking secrets."""
    return await _get_gateway(request).check_health()


@router.get("/preview")
async def get_persona_preview_endpoint(
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_READ)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Generate deterministic structured preview directly from saved onboarding data."""
    return await preview_onboarding_persona(db, ctx=ctx)


@router.get("/active", response_model=ActivePersonaResponse)
async def get_active_persona_endpoint(
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_READ)),
    db: AsyncSession = Depends(get_db),
) -> ActivePersonaResponse:
    """Retrieve the active CreatorPersona and active PersonaVersion."""
    return await get_active_persona(db, ctx=ctx)


@router.put("/active", response_model=ActivePersonaResponse)
async def edit_active_persona_endpoint(
    request: Request,
    payload: EditPersonaRequest,
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_WRITE)),
    db: AsyncSession = Depends(get_db),
) -> ActivePersonaResponse:
    """Save manual persona edits by creating a new immutable PersonaVersion."""
    return await edit_persona_create_version(
        db,
        ctx=ctx,
        gateway=_get_gateway(request),
        payload=payload,
    )


@router.post("/lock", response_model=ActivePersonaResponse)
async def lock_persona_fields_endpoint(
    payload: LockFieldsRequest,
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_LOCK)),
    db: AsyncSession = Depends(get_db),
) -> ActivePersonaResponse:
    """Lock specific persona fields/sections against AI refinement or rollback overwrites."""
    return await lock_persona_fields(db, ctx=ctx, fields=payload.fields)


@router.post("/unlock", response_model=ActivePersonaResponse)
async def unlock_persona_fields_endpoint(
    payload: LockFieldsRequest,
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_LOCK)),
    db: AsyncSession = Depends(get_db),
) -> ActivePersonaResponse:
    """Unlock previously protected persona fields/sections."""
    return await unlock_persona_fields(db, ctx=ctx, fields=payload.fields)


@router.get("/history", response_model=list[PersonaVersionSummaryResponse])
async def get_persona_history_endpoint(
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_READ)),
    db: AsyncSession = Depends(get_db),
) -> list[PersonaVersionSummaryResponse]:
    """Return immutable persona version timeline sorted newest first."""
    return await list_persona_history(db, ctx=ctx)


@router.get("/compare", response_model=PersonaCompareResponse)
async def compare_persona_versions_endpoint(
    from_version: int = Query(..., ge=1),
    to_version: int = Query(..., ge=1),
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_READ)),
    db: AsyncSession = Depends(get_db),
) -> PersonaCompareResponse:
    """Compare changed fields between two historical persona versions."""
    return await compare_persona_versions(
        db,
        ctx=ctx,
        from_version_number=from_version,
        to_version_number=to_version,
    )


@router.post("/rollback", response_model=ActivePersonaResponse)
async def rollback_persona_endpoint(
    request: Request,
    payload: RollbackPersonaRequest,
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_ROLLBACK)),
    db: AsyncSession = Depends(get_db),
) -> ActivePersonaResponse:
    """Restore an earlier persona version into a new immutable version keeping locked fields."""
    return await rollback_persona_version(
        db,
        ctx=ctx,
        gateway=_get_gateway(request),
        payload=payload,
    )


@router.post("/ai-refine/preview", response_model=AIRefinementPreviewResponse)
async def ai_refine_preview_endpoint(
    request: Request,
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_AI_REFINE)),
    db: AsyncSession = Depends(get_db),
) -> AIRefinementPreviewResponse:
    """Request proposed refinement diff from local Ollama via AIModelGateway."""
    limiter = _get_rate_limiter(request)
    await limiter.check_and_increment(
        bucket=f"ai_refine:{ctx.organization_id}:{ctx.user.user_id}",
        limit=10,
        window_seconds=300,
    )
    return await request_ai_refinement_preview(
        db,
        ctx=ctx,
        gateway=_get_gateway(request),
    )


@router.post("/ai-refine/approve", response_model=ActivePersonaResponse)
async def ai_refine_approve_endpoint(
    request: Request,
    payload: ApproveAIRefinementRequest,
    ctx: TenantContext = Depends(require_permission(Permission.PERSONA_AI_REFINE)),
    db: AsyncSession = Depends(get_db),
) -> ActivePersonaResponse:
    """Approve and persist proposed AI refinement into a new immutable AI_REFINED version."""
    return await approve_ai_refinement(
        db,
        ctx=ctx,
        gateway=_get_gateway(request),
        payload=payload,
    )
