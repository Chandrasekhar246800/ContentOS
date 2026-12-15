"""Persistent creator profile and multi-step onboarding workflow engine."""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from contentos.core.audit.service import record_audit_event
from contentos.infra.tenant_context import TenantContext
from contentos.intelligence.models import (
    CreatorOnboardingSession,
    CreatorPersona,
    CreatorProfile,
    PersonaVersion,
)
from contentos.intelligence.schemas import (
    AudienceStepData,
    ContentPreferencesStepData,
    CreateCreatorProfileRequest,
    CreatorInfoStepData,
    CreatorProfileResponse,
    GoalsStepData,
    ImportedContentMetricRow,
    ManualAnalyticsImportSummary,
    NicheStepData,
    OnboardingProgressResponse,
    OnboardingStepKey,
    OnboardingStepValidationResponse,
    PlatformsStepData,
    UpdateCreatorProfileRequest,
)

MAX_MANUAL_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MiB hard upload cap
MAX_MANUAL_UPLOAD_ROWS = 500

STEP_INDEX_MAP: dict[OnboardingStepKey, int] = {
    "welcome": 1,
    "creator-info": 2,
    "niche": 3,
    "audience": 4,
    "content-preferences": 5,
    "platforms": 6,
    "goals": 7,
}

REQUIRED_COMPLETION_STEPS: tuple[OnboardingStepKey, ...] = (
    "creator-info",
    "niche",
    "audience",
    "content-preferences",
    "goals",
)

STEP_VALIDATORS: dict[OnboardingStepKey, type[BaseModel]] = {
    "creator-info": CreatorInfoStepData,
    "niche": NicheStepData,
    "audience": AudienceStepData,
    "content-preferences": ContentPreferencesStepData,
    "platforms": PlatformsStepData,
    "goals": GoalsStepData,
}

_DANGEROUS_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _require_workspace_id(ctx: TenantContext) -> uuid.UUID:
    if ctx.workspace_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Active workspace context (X-Workspace-Id) is required.",
        )
    return ctx.workspace_id


def sanitize_cell_text(value: Any, *, max_length: int = 240) -> str:
    """Sanitize uploaded string fields to block CSV formula/HTML injection."""
    raw = str(value or "").replace("\x00", "").replace("<", "").replace(">", "").strip()
    if raw.startswith(_DANGEROUS_FORMULA_PREFIXES):
        raw = raw.lstrip("=+-@\t\r").strip()
    return raw[:max_length]


def _parse_optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    try:
        parsed = int(float(str(value).replace(",", "").strip()))
        return parsed if parsed >= 0 else None
    except ValueError:
        return None


def _parse_optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    try:
        parsed = float(str(value).replace(",", "").strip())
        return round(parsed, 2) if parsed >= 0 else None
    except ValueError:
        return None


_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "title": ("title", "video_title", "post_title", "caption", "name", "content"),
    "platform": ("platform", "channel", "source"),
    "published_at": ("published_at", "publish_date", "date", "posted_at", "timestamp"),
    "views": ("views", "view_count", "impressions", "plays"),
    "likes": ("likes", "like_count", "reactions"),
    "comments": ("comments", "comment_count", "replies"),
    "shares": ("shares", "share_count", "reposts", "saves"),
    "watch_time_minutes": ("watch_time_minutes", "watch_time", "avg_watch_minutes"),
}


def parse_manual_analytics_upload(
    *,
    raw_bytes: bytes,
    filename: str,
    content_type: str | None = None,
) -> ManualAnalyticsImportSummary:
    """Validate and parse CSV or JSON analytics upload without fabricating missing fields."""
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(raw_bytes) > MAX_MANUAL_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Manual analytics upload exceeds 2 MB limit.",
        )

    lower_name = filename.lower().strip()
    is_csv = lower_name.endswith(".csv") or (content_type or "").startswith("text/csv")
    is_json = lower_name.endswith(".json") or (content_type or "").endswith("json")
    if not (is_csv or is_json):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Only .csv and .json analytics exports are allowed.",
        )

    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Analytics file must be valid UTF-8 text.",
        ) from exc

    raw_records: list[dict[str, Any]] = []
    detected_columns: list[str] = []
    source_format: str = "csv" if is_csv and not lower_name.endswith(".json") else "json"

    if source_format == "csv":
        reader = csv.DictReader(io.StringIO(decoded))
        if not reader.fieldnames:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file must contain a header row.",
            )
        detected_columns = [
            sanitize_cell_text(col, max_length=80) for col in reader.fieldnames if col
        ]
        for idx, row in enumerate(reader):
            if idx >= MAX_MANUAL_UPLOAD_ROWS:
                break
            raw_records.append({str(k): v for k, v in row.items() if k is not None})
    else:
        try:
            loaded = json.loads(decoded)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON analytics payload.",
            ) from exc
        if isinstance(loaded, dict):
            for candidate_key in ("items", "rows", "videos", "posts", "data"):
                if isinstance(loaded.get(candidate_key), list):
                    loaded = loaded[candidate_key]
                    break
        if not isinstance(loaded, list):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="JSON analytics file must contain a list of content metric objects.",
            )
        for item in loaded[:MAX_MANUAL_UPLOAD_ROWS]:
            if isinstance(item, dict):
                raw_records.append(item)
                for key in item:
                    clean_key = sanitize_cell_text(key, max_length=80)
                    if clean_key and clean_key not in detected_columns:
                        detected_columns.append(clean_key)

    if not raw_records:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No content metric rows were found in the uploaded file.",
        )

    lower_col_map = {col.lower().strip(): col for col in detected_columns}
    column_mapping: dict[str, str] = {}
    for canonical, aliases in _COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lower_col_map:
                column_mapping[canonical] = lower_col_map[alias]
                break

    if "title" not in column_mapping:
        # Use first column as title fallback only when header explicitly exists
        column_mapping["title"] = detected_columns[0]

    parsed_rows: list[ImportedContentMetricRow] = []
    warnings: list[str] = []
    views_sum = 0
    views_count = 0
    likes_sum = 0
    likes_count = 0
    comments_sum = 0
    comments_count = 0
    shares_sum = 0
    shares_count = 0

    for row in raw_records:
        title_col = column_mapping["title"]
        title = sanitize_cell_text(row.get(title_col), max_length=240)
        if not title:
            continue
        views = (
            _parse_optional_int(row.get(column_mapping["views"]))
            if "views" in column_mapping
            else None
        )
        likes = (
            _parse_optional_int(row.get(column_mapping["likes"]))
            if "likes" in column_mapping
            else None
        )
        comments = (
            _parse_optional_int(row.get(column_mapping["comments"]))
            if "comments" in column_mapping
            else None
        )
        shares = (
            _parse_optional_int(row.get(column_mapping["shares"]))
            if "shares" in column_mapping
            else None
        )
        watch_time = (
            _parse_optional_float(row.get(column_mapping["watch_time_minutes"]))
            if "watch_time_minutes" in column_mapping
            else None
        )
        platform = (
            sanitize_cell_text(row.get(column_mapping["platform"]), max_length=40)
            if "platform" in column_mapping and row.get(column_mapping["platform"]) is not None
            else None
        )
        published_at = (
            sanitize_cell_text(row.get(column_mapping["published_at"]), max_length=50)
            if "published_at" in column_mapping
            and row.get(column_mapping["published_at"]) is not None
            else None
        )

        if views is not None:
            views_sum += views
            views_count += 1
        if likes is not None:
            likes_sum += likes
            likes_count += 1
        if comments is not None:
            comments_sum += comments
            comments_count += 1
        if shares is not None:
            shares_sum += shares
            shares_count += 1

        parsed_rows.append(
            ImportedContentMetricRow(
                title=title,
                platform=platform,
                published_at=published_at,
                views=views,
                likes=likes,
                comments=comments,
                shares=shares,
                watch_time_minutes=watch_time,
            )
        )

    if not parsed_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded rows had no usable content titles.",
        )

    if views_count == 0:
        warnings.append("No view metric column detected; views stored as unavailable (null).")

    return ManualAnalyticsImportSummary(
        source_format="csv" if source_format == "csv" else "json",
        file_name=sanitize_cell_text(filename, max_length=120) or "manual_import",
        row_count=len(parsed_rows),
        detected_columns=detected_columns,
        column_mapping=column_mapping,
        observed_totals={
            "views": views_sum if views_count > 0 else None,
            "likes": likes_sum if likes_count > 0 else None,
            "comments": comments_sum if comments_count > 0 else None,
            "shares": shares_sum if shares_count > 0 else None,
            "avg_views": round(views_sum / views_count, 2) if views_count > 0 else None,
        },
        sample_rows=parsed_rows[:10],
        warnings=warnings,
    )


def validate_step_payload(
    step_key: OnboardingStepKey, payload: dict[str, Any]
) -> OnboardingStepValidationResponse:
    """Validate and normalize a single onboarding step payload."""
    if step_key == "welcome":
        return OnboardingStepValidationResponse(
            step_key="welcome",
            valid=True,
            normalized_payload={"acknowledged": bool(payload.get("acknowledged", True))},
            errors=[],
        )

    model_cls = STEP_VALIDATORS[step_key]
    try:
        validated = model_cls.model_validate(payload)
        return OnboardingStepValidationResponse(
            step_key=step_key,
            valid=True,
            normalized_payload=validated.model_dump(mode="json"),
            errors=[],
        )
    except ValidationError as exc:
        errors = [
            f"{'.'.join(str(part) for part in err['loc']) or step_key}: {err['msg']}"
            for err in exc.errors()
        ]
        return OnboardingStepValidationResponse(
            step_key=step_key,
            valid=False,
            normalized_payload={},
            errors=errors,
        )


def serialize_creator_profile(profile: CreatorProfile) -> CreatorProfileResponse:
    """Map ORM CreatorProfile into typed API schema."""
    return CreatorProfileResponse(
        id=profile.id,
        organization_id=profile.organization_id,
        workspace_id=profile.workspace_id,
        user_id=profile.user_id,
        display_name=profile.display_name,
        brand_name=profile.brand_name,
        primary_language=profile.primary_language,
        secondary_languages=list(profile.secondary_languages or []),
        country_code=profile.country_code,
        target_geographies=list(profile.target_geographies or []),
        primary_platform=profile.primary_platform,
        active_platforms=list(profile.active_platforms or []),
        instagram_username=profile.instagram_username,
        youtube_channel_handle=profile.youtube_channel_handle,
        onboarding_status=profile.onboarding_status,
        current_step=profile.current_step,
        onboarding_completed_at=profile.onboarding_completed_at,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def serialize_onboarding_progress(
    session_row: CreatorOnboardingSession,
) -> OnboardingProgressResponse:
    """Map ORM CreatorOnboardingSession into typed progress response."""
    return OnboardingProgressResponse(
        session_id=session_row.id,
        creator_id=session_row.creator_id,
        organization_id=session_row.organization_id,
        workspace_id=session_row.workspace_id,
        status=session_row.status,
        current_step=session_row.current_step,
        completed_steps=list(session_row.completed_steps or []),
        step_payloads=dict(session_row.step_payloads or {}),
        manual_import_baseline=(
            dict(session_row.manual_import_baseline)
            if session_row.manual_import_baseline is not None
            else None
        ),
        last_saved_at=session_row.last_saved_at,
        updated_at=session_row.updated_at,
    )


async def get_workspace_creator_profile(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    creator_id: uuid.UUID | None = None,
    lock_for_update: bool = False,
) -> CreatorProfile:
    """Resolve active CreatorProfile strictly within tenant/workspace RLS context."""
    workspace_id = _require_workspace_id(ctx)
    stmt = select(CreatorProfile).where(
        CreatorProfile.organization_id == ctx.organization_id,
        CreatorProfile.workspace_id == workspace_id,
        CreatorProfile.deleted_at.is_(None),
    )
    if creator_id is not None:
        stmt = stmt.where(CreatorProfile.id == creator_id)
    else:
        stmt = stmt.order_by(CreatorProfile.created_at.asc())
    if lock_for_update:
        stmt = stmt.with_for_update()

    profile = (await db.execute(stmt)).scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Creator profile not found in the active workspace.",
        )
    return profile


def _assert_creator_mutation_access(ctx: TenantContext, profile: CreatorProfile) -> None:
    """Ensure only the creator owner or workspace/org admin roles edit onboarding."""
    if profile.user_id == ctx.user.user_id:
        return
    if ctx.org_role in {"org_owner", "org_admin"} or ctx.workspace_role == "manager":
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only the creator owner or authorized workspace managers may modify this profile.",
    )


async def create_creator_profile(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    payload: CreateCreatorProfileRequest,
) -> CreatorProfile:
    """Create a workspace creator profile (one active profile per user+workspace)."""
    workspace_id = _require_workspace_id(ctx)
    existing = (
        await db.execute(
            select(CreatorProfile).where(
                CreatorProfile.organization_id == ctx.organization_id,
                CreatorProfile.workspace_id == workspace_id,
                CreatorProfile.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Workspace already has an active creator profile.",
        )

    profile = CreatorProfile(
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        user_id=ctx.user.user_id,
        display_name=payload.creator_name.strip(),
        brand_name=payload.brand_name.strip() if payload.brand_name else None,
        primary_language=payload.primary_language.strip(),
        secondary_languages=payload.secondary_languages,
        country_code=payload.country_code.strip().upper(),
        target_geographies=payload.target_geographies,
        primary_platform=payload.primary_platform,
        active_platforms=list(payload.active_platforms),
        instagram_username=(
            payload.instagram_username.strip().lstrip("@")
            if payload.instagram_username
            else None
        ),
        youtube_channel_handle=(
            payload.youtube_channel_handle.strip() if payload.youtube_channel_handle else None
        ),
        onboarding_status="not_started",
        current_step=1,
    )
    db.add(profile)
    await db.flush()
    await db.refresh(profile)

    await record_audit_event(
        db,
        action="creator.profile_created",
        resource_type="creator_profile",
        resource_id=str(profile.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={"workspace_id": str(workspace_id)},
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await db.commit()
    return profile


async def update_creator_profile(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    payload: UpdateCreatorProfileRequest,
) -> CreatorProfile:
    """Update creator identity fields inside the active workspace."""
    profile = await get_workspace_creator_profile(db, ctx=ctx, lock_for_update=True)
    _assert_creator_mutation_access(ctx, profile)

    if payload.creator_name is not None:
        profile.display_name = payload.creator_name.strip()
    if payload.brand_name is not None:
        profile.brand_name = payload.brand_name.strip() or None
    if payload.primary_language is not None:
        profile.primary_language = payload.primary_language.strip()
    if payload.secondary_languages is not None:
        profile.secondary_languages = payload.secondary_languages
    if payload.country_code is not None:
        profile.country_code = payload.country_code.strip().upper()
    if payload.target_geographies is not None:
        profile.target_geographies = payload.target_geographies
    if payload.primary_platform is not None:
        profile.primary_platform = payload.primary_platform
    if payload.active_platforms is not None:
        profile.active_platforms = list(payload.active_platforms)
    if payload.instagram_username is not None:
        profile.instagram_username = payload.instagram_username.strip().lstrip("@") or None
    if payload.youtube_channel_handle is not None:
        profile.youtube_channel_handle = payload.youtube_channel_handle.strip() or None

    await db.flush()
    await db.refresh(profile)

    await record_audit_event(
        db,
        action="creator.profile_updated",
        resource_type="creator_profile",
        resource_id=str(profile.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={"workspace_id": str(profile.workspace_id)},
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await db.commit()
    return profile


async def _ensure_onboarding_session(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    creator_profile_id: uuid.UUID | None = None,
    initial_creator_name: str | None = None,
) -> tuple[CreatorProfile, CreatorOnboardingSession]:
    """Ensure creator profile + onboarding session exist inside the active RLS transaction."""
    workspace_id = _require_workspace_id(ctx)
    stmt = select(CreatorProfile).where(
        CreatorProfile.organization_id == ctx.organization_id,
        CreatorProfile.workspace_id == workspace_id,
        CreatorProfile.deleted_at.is_(None),
    )
    if creator_profile_id is not None:
        stmt = stmt.where(CreatorProfile.id == creator_profile_id)
    else:
        stmt = stmt.order_by(CreatorProfile.created_at.asc())

    profile = (await db.execute(stmt)).scalar_one_or_none()
    if profile is None:
        if creator_profile_id is not None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Creator profile not found in the active workspace.",
            )
        profile = CreatorProfile(
            organization_id=ctx.organization_id,
            workspace_id=workspace_id,
            user_id=ctx.user.user_id,
            display_name=(initial_creator_name or ctx.user.full_name or "Creator").strip(),
            primary_language="English",
            secondary_languages=[],
            country_code="IN",
            target_geographies=["India"],
            primary_platform="youtube",
            active_platforms=["youtube"],
            onboarding_status="in_progress",
            current_step=1,
        )
        db.add(profile)
        await db.flush()
        await db.refresh(profile)
    else:
        _assert_creator_mutation_access(ctx, profile)

    session_row = (
        await db.execute(
            select(CreatorOnboardingSession)
            .where(
                CreatorOnboardingSession.creator_id == profile.id,
                CreatorOnboardingSession.organization_id == ctx.organization_id,
            )
            .order_by(CreatorOnboardingSession.created_at.desc())
        )
    ).scalar_one_or_none()

    if session_row is None:
        session_row = CreatorOnboardingSession(
            organization_id=ctx.organization_id,
            workspace_id=workspace_id,
            creator_id=profile.id,
            created_by_user_id=ctx.user.user_id,
            current_step=1,
            completed_steps=[],
            step_payloads={},
            status="in_progress",
            last_saved_at=datetime.now(UTC),
        )
        db.add(session_row)
        if profile.onboarding_status == "not_started":
            profile.onboarding_status = "in_progress"
        await db.flush()
        await db.refresh(session_row)
        await record_audit_event(
            db,
            action="creator.onboarding_started",
            resource_type="creator_onboarding_session",
            resource_id=str(session_row.id),
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user.user_id,
            metadata={"creator_id": str(profile.id)},
            correlation_id=ctx.user.correlation_id,
            raw_ip=ctx.user.client_ip,
        )

    await db.flush()
    await db.refresh(profile)
    await db.refresh(session_row)
    return profile, session_row


async def start_or_resume_onboarding(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    creator_profile_id: uuid.UUID | None = None,
    initial_creator_name: str | None = None,
) -> tuple[CreatorProfile, CreatorOnboardingSession]:
    """Ensure creator profile + onboarding session exist and commit transaction."""
    profile, session_row = await _ensure_onboarding_session(
        db,
        ctx=ctx,
        creator_profile_id=creator_profile_id,
        initial_creator_name=initial_creator_name,
    )
    await db.commit()
    return profile, session_row


async def get_onboarding_progress(
    db: AsyncSession,
    *,
    ctx: TenantContext,
) -> CreatorOnboardingSession:
    """Return latest persisted onboarding session for the active workspace."""
    workspace_id = _require_workspace_id(ctx)
    session_row = (
        await db.execute(
            select(CreatorOnboardingSession)
            .where(
                CreatorOnboardingSession.organization_id == ctx.organization_id,
                CreatorOnboardingSession.workspace_id == workspace_id,
            )
            .order_by(CreatorOnboardingSession.created_at.desc())
        )
    ).scalar_one_or_none()
    if session_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding has not been started in this workspace.",
        )
    return session_row


async def save_onboarding_step(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    step_key: OnboardingStepKey,
    payload: dict[str, Any],
    mark_completed: bool,
) -> CreatorOnboardingSession:
    """Validate and persist a single onboarding step server-side."""
    profile, session_row = await _ensure_onboarding_session(db, ctx=ctx)
    _assert_creator_mutation_access(ctx, profile)

    # Lock session row during mutation to prevent concurrent autosave races
    locked_session = (
        await db.execute(
            select(CreatorOnboardingSession)
            .where(CreatorOnboardingSession.id == session_row.id)
            .with_for_update()
        )
    ).scalar_one()

    validation = validate_step_payload(step_key, payload)
    if not validation.valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(validation.errors),
        )

    step_payloads = dict(locked_session.step_payloads or {})
    step_payloads[step_key] = validation.normalized_payload
    locked_session.step_payloads = step_payloads

    step_num = STEP_INDEX_MAP[step_key]
    completed = sorted(
        {
            int(s)
            for s in (locked_session.completed_steps or [])
            if isinstance(s, int)
        }
        | ({step_num} if mark_completed else set())
    )
    locked_session.completed_steps = completed
    locked_session.current_step = max(locked_session.current_step, min(step_num + 1, 9))
    locked_session.last_saved_at = datetime.now(UTC)

    # Mirror identity fields onto CreatorProfile when step 2 saves
    if step_key == "creator-info":
        info = CreatorInfoStepData.model_validate(validation.normalized_payload)
        profile.display_name = info.creator_name
        profile.brand_name = info.brand_name
        profile.primary_language = info.primary_language
        profile.secondary_languages = info.secondary_languages
        profile.country_code = info.country_code.upper()
        profile.target_geographies = info.target_geographies
        profile.primary_platform = info.primary_content_platform
        profile.active_platforms = list(info.active_platforms)
        profile.instagram_username = info.instagram_username
        profile.youtube_channel_handle = info.youtube_channel_handle

    if profile.onboarding_status == "not_started":
        profile.onboarding_status = "in_progress"
    profile.current_step = locked_session.current_step

    await db.flush()
    await db.refresh(locked_session)
    await db.commit()
    return locked_session


async def save_manual_analytics_import(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    raw_bytes: bytes,
    filename: str,
    content_type: str | None = None,
) -> ManualAnalyticsImportSummary:
    """Parse and attach a validated manual analytics baseline to onboarding."""
    summary = parse_manual_analytics_upload(
        raw_bytes=raw_bytes,
        filename=filename,
        content_type=content_type,
    )
    profile, session_row = await _ensure_onboarding_session(db, ctx=ctx)
    _assert_creator_mutation_access(ctx, profile)

    locked_session = (
        await db.execute(
            select(CreatorOnboardingSession)
            .where(CreatorOnboardingSession.id == session_row.id)
            .with_for_update()
        )
    ).scalar_one()

    summary_dict = summary.model_dump(mode="json")
    locked_session.manual_import_baseline = summary_dict
    step_payloads = dict(locked_session.step_payloads or {})
    platforms_payload = dict(step_payloads.get("platforms", {}))
    platforms_payload["manual_import_summary"] = summary_dict
    step_payloads["platforms"] = platforms_payload
    locked_session.step_payloads = step_payloads
    locked_session.last_saved_at = datetime.now(UTC)

    await db.flush()
    await record_audit_event(
        db,
        action="creator.manual_analytics_imported",
        resource_type="creator_onboarding_session",
        resource_id=str(locked_session.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={
            "row_count": summary.row_count,
            "source_format": summary.source_format,
        },
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    await db.commit()
    return summary


async def load_existing_completed_persona(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    creator_id: uuid.UUID,
) -> tuple[CreatorPersona, PersonaVersion] | None:
    """Fetch existing persona + active version if already created."""
    persona = (
        await db.execute(
            select(CreatorPersona).where(
                CreatorPersona.organization_id == organization_id,
                CreatorPersona.creator_id == creator_id,
            )
        )
    ).scalar_one_or_none()
    if persona is None or persona.active_version_id is None:
        return None
    version = (
        await db.execute(
            select(PersonaVersion).where(
                PersonaVersion.id == persona.active_version_id,
                PersonaVersion.organization_id == organization_id,
            )
        )
    ).scalar_one_or_none()
    if version is None:
        return None
    return persona, version
