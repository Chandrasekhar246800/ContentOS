"""Creator Profile & Onboarding API endpoints (/api/v1/creators)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Request, UploadFile, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.permissions.rbac import Permission
from contentos.infra.rate_limiter import RateLimiter
from contentos.infra.tenant_context import TenantContext, get_db, require_permission
from contentos.intelligence.onboarding_service import (
    create_creator_profile,
    get_onboarding_progress,
    get_workspace_creator_profile,
    save_manual_analytics_import,
    save_onboarding_step,
    serialize_creator_profile,
    serialize_onboarding_progress,
    start_or_resume_onboarding,
    update_creator_profile,
    validate_step_payload,
)
from contentos.intelligence.persona_service import complete_onboarding_transactional
from contentos.intelligence.schemas import (
    CompleteOnboardingRequest,
    CompleteOnboardingResponse,
    CreateCreatorProfileRequest,
    CreatorProfileResponse,
    ManualAnalyticsImportSummary,
    OnboardingProgressResponse,
    OnboardingStepValidationResponse,
    PlatformEligibilityInfo,
    SaveOnboardingStepRequest,
    StartOnboardingRequest,
    UpdateCreatorProfileRequest,
)
from contentos.shared_ai.gateway import AIModelGateway

router = APIRouter(prefix="/creators", tags=["creators"])


def _get_gateway(request: Request) -> AIModelGateway:
    return request.app.state.ai_gateway  # type: ignore[no-any-return]


def _get_rate_limiter(request: Request) -> RateLimiter:
    redis_client: Redis = request.app.state.redis_client
    return RateLimiter(redis_client)


@router.post(
    "",
    response_model=CreatorProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_profile_endpoint(
    payload: CreateCreatorProfileRequest,
    ctx: TenantContext = Depends(require_permission(Permission.CREATOR_WRITE)),
    db: AsyncSession = Depends(get_db),
) -> CreatorProfileResponse:
    """Create creator profile in the active workspace."""
    profile = await create_creator_profile(db, ctx=ctx, payload=payload)
    return serialize_creator_profile(profile)


@router.get("/me", response_model=CreatorProfileResponse)
async def get_my_creator_profile(
    ctx: TenantContext = Depends(require_permission(Permission.CREATOR_READ)),
    db: AsyncSession = Depends(get_db),
) -> CreatorProfileResponse:
    """Retrieve the active workspace creator profile."""
    profile = await get_workspace_creator_profile(db, ctx=ctx)
    return serialize_creator_profile(profile)


@router.patch("/me", response_model=CreatorProfileResponse)
async def update_my_creator_profile(
    payload: UpdateCreatorProfileRequest,
    ctx: TenantContext = Depends(require_permission(Permission.CREATOR_WRITE)),
    db: AsyncSession = Depends(get_db),
) -> CreatorProfileResponse:
    """Update creator identity metadata in the active workspace."""
    profile = await update_creator_profile(db, ctx=ctx, payload=payload)
    return serialize_creator_profile(profile)


@router.get("/platforms/eligibility", response_model=list[PlatformEligibilityInfo])
async def get_platform_eligibility(
    _ctx: TenantContext = Depends(require_permission(Permission.CREATOR_READ)),
) -> list[PlatformEligibilityInfo]:
    """Report Phase 1 platform connector availability honestly without faking connections."""
    return [
        PlatformEligibilityInfo(
            platform="youtube",
            oauth_available_in_phase=False,
            connection_status="not_connected",
            eligibility_note=(
                "Official YouTube Data & Analytics OAuth sync is scheduled for Content Discovery "
                "(Phase 2). You can upload exported CSV/JSON channel analytics below."
            ),
            supported_in_current_phase=[
                "Manual CSV/JSON analytics baseline upload",
                "Channel handle & reference links",
            ],
        ),
        PlatformEligibilityInfo(
            platform="instagram",
            oauth_available_in_phase=False,
            connection_status="not_connected",
            eligibility_note=(
                "Official Meta Instagram Graph API integration requires Business or Creator "
                "account eligibility and is scheduled for Content Discovery (Phase 2). Passwords "
                "are never requested."
            ),
            supported_in_current_phase=[
                "Username storage without credentials",
                "Manual CSV/JSON analytics baseline upload",
            ],
        ),
    ]


@router.post("/onboarding/start", response_model=OnboardingProgressResponse)
async def start_onboarding_endpoint(
    payload: StartOnboardingRequest,
    ctx: TenantContext = Depends(require_permission(Permission.CREATOR_WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OnboardingProgressResponse:
    """Start or resume persistent server-side onboarding in the active workspace."""
    _profile, session_row = await start_or_resume_onboarding(
        db,
        ctx=ctx,
        creator_profile_id=payload.creator_profile_id,
        initial_creator_name=payload.initial_creator_name,
    )
    return serialize_onboarding_progress(session_row)


@router.get("/onboarding/progress", response_model=OnboardingProgressResponse)
async def get_onboarding_progress_endpoint(
    ctx: TenantContext = Depends(require_permission(Permission.CREATOR_READ)),
    db: AsyncSession = Depends(get_db),
) -> OnboardingProgressResponse:
    """Retrieve persisted onboarding progress."""
    session_row = await get_onboarding_progress(db, ctx=ctx)
    return serialize_onboarding_progress(session_row)


@router.put("/onboarding/steps", response_model=OnboardingProgressResponse)
async def save_onboarding_step_endpoint(
    payload: SaveOnboardingStepRequest,
    ctx: TenantContext = Depends(require_permission(Permission.CREATOR_WRITE)),
    db: AsyncSession = Depends(get_db),
) -> OnboardingProgressResponse:
    """Validate and autosave a single onboarding step."""
    session_row = await save_onboarding_step(
        db,
        ctx=ctx,
        step_key=payload.step_key,
        payload=payload.payload,
        mark_completed=payload.mark_completed,
    )
    return serialize_onboarding_progress(session_row)


@router.post("/onboarding/validate-step", response_model=OnboardingStepValidationResponse)
async def validate_onboarding_step_endpoint(
    payload: SaveOnboardingStepRequest,
    _ctx: TenantContext = Depends(require_permission(Permission.CREATOR_READ)),
) -> OnboardingStepValidationResponse:
    """Validate a step payload without modifying database state."""
    return validate_step_payload(payload.step_key, payload.payload)


@router.post(
    "/onboarding/manual-import",
    response_model=ManualAnalyticsImportSummary,
)
async def upload_manual_analytics_endpoint(
    request: Request,
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(require_permission(Permission.CREATOR_WRITE)),
    db: AsyncSession = Depends(get_db),
) -> ManualAnalyticsImportSummary:
    """Safely parse and persist manual CSV/JSON creator analytics export."""
    limiter = _get_rate_limiter(request)
    await limiter.check_and_increment(
        bucket=f"manual_import:{ctx.organization_id}:{ctx.user.user_id}",
        limit=20,
        window_seconds=300,
    )
    raw_bytes = await file.read()
    return await save_manual_analytics_import(
        db,
        ctx=ctx,
        raw_bytes=raw_bytes,
        filename=file.filename or "analytics.csv",
        content_type=file.content_type,
    )


@router.post("/onboarding/complete", response_model=CompleteOnboardingResponse)
async def complete_onboarding_endpoint(
    request: Request,
    payload: CompleteOnboardingRequest,
    ctx: TenantContext = Depends(require_permission(Permission.CREATOR_WRITE)),
    db: AsyncSession = Depends(get_db),
) -> CompleteOnboardingResponse:
    """Idempotently complete onboarding and activate CreatorPersona + PersonaVersion v1."""
    return await complete_onboarding_transactional(
        db,
        ctx=ctx,
        gateway=_get_gateway(request),
        idempotency_key=payload.idempotency_key,
        locked_fields=payload.locked_fields,
        use_ai_summary=payload.use_ai_summary,
    )
