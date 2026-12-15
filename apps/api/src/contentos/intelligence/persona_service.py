"""Persona Intelligence Engine: compilation, versioning, locking, AI refinement, rollback."""

from __future__ import annotations

import copy
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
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
from contentos.intelligence.onboarding_service import (
    REQUIRED_COMPLETION_STEPS,
    _assert_creator_mutation_access,
    _require_workspace_id,
    get_workspace_creator_profile,
    serialize_creator_profile,
    validate_step_payload,
)
from contentos.intelligence.schemas import (
    ActivePersonaResponse,
    AIRefinementPreviewResponse,
    ApproveAIRefinementRequest,
    CompleteOnboardingResponse,
    EditPersonaRequest,
    PersonaCompareResponse,
    PersonaDiffEntry,
    PersonaVersionDetailResponse,
    PersonaVersionSummaryResponse,
    RollbackPersonaRequest,
)
from contentos.shared_ai.gateway import (
    AIGatewayUnavailableError,
    AIModelGateway,
    AIOutputValidationError,
    AITaskProfile,
)

PERSONA_SECTION_KEYS: tuple[str, ...] = (
    "identity_data",
    "niche_data",
    "audience_data",
    "style_data",
    "personality_data",
    "constraints_data",
    "goals_data",
    "competitors_data",
)


def _normalize_lock_paths(fields: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in fields:
        path = raw.strip()
        if not path or path in seen:
            continue
        seen.add(path)
        cleaned.append(path[:120])
    return sorted(cleaned)


def _is_field_locked(locked_fields: set[str], section: str, key: str) -> bool:
    return (
        section in locked_fields
        or f"{section}.{key}" in locked_fields
        or key in locked_fields
    )


def _build_deterministic_summary(sections: dict[str, dict[str, Any]]) -> str:
    """Create a grounded, factual persona summary without fabricating unverified metrics."""
    identity = sections["identity_data"]
    niche = sections["niche_data"]
    audience = sections["audience_data"]
    constraints = sections["constraints_data"]
    goals = sections["goals_data"]

    creator_name = identity.get("creator_name", "Creator")
    primary_platform = identity.get("primary_content_platform", "youtube")
    primary_language = identity.get("primary_language", "English")
    primary_niche = niche.get("primary_niche", "General")
    avoid = niche.get("topics_to_avoid", [])
    knowledge = audience.get("audience_knowledge_level", "intermediate")
    cadence = constraints.get("videos_per_week", 2)
    primary_goal = goals.get("primary_goal", "engagement")

    avoid_phrase = f" Hard exclusions: {', '.join(avoid[:4])}." if avoid else ""
    return (
        f"{creator_name} creates {primary_language} content focused on {primary_niche} "
        f"primarily on {primary_platform} for a {knowledge} audience. "
        f"Production cadence is {cadence} videos/week aligned around "
        f"'{primary_goal}'.{avoid_phrase}"
    )


def _compile_sections_from_onboarding(
    profile: CreatorProfile,
    session_row: CreatorOnboardingSession,
) -> dict[str, dict[str, Any]]:
    """Transform persistent onboarding steps deterministically into PersonaVersion sections."""
    payloads = dict(session_row.step_payloads or {})

    missing_steps: list[str] = []
    for step_key in REQUIRED_COMPLETION_STEPS:
        if step_key not in payloads:
            missing_steps.append(step_key)
        else:
            check = validate_step_payload(step_key, payloads[step_key])
            if not check.valid:
                missing_steps.append(f"{step_key} ({'; '.join(check.errors)})")

    if missing_steps:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Cannot complete onboarding; incomplete or invalid steps: "
                f"{', '.join(missing_steps)}"
            ),
        )

    creator_info = payloads["creator-info"]
    niche = payloads["niche"]
    audience = payloads["audience"]
    prefs = payloads["content-preferences"]
    platforms = payloads.get("platforms", {})
    goals = payloads["goals"]

    baseline = session_row.manual_import_baseline or platforms.get("manual_import_summary")
    performance_baseline: dict[str, Any] = (
        {
            "status": "observed_manual_import",
            "is_observed_data": True,
            "summary": baseline,
        }
        if baseline
        else {
            "status": "unknown",
            "is_observed_data": False,
            "note": "No connected platform metrics or manual CSV/JSON baseline provided yet.",
        }
    )

    return {
        "identity_data": creator_info,
        "niche_data": niche,
        "audience_data": audience,
        "style_data": {"content_styles": prefs.get("content_styles", [])},
        "personality_data": prefs.get("personality", {}),
        "constraints_data": prefs.get("production_constraints", {}),
        "goals_data": goals,
        "competitors_data": {
            "competitors": platforms.get("competitors", []),
            "platform_modes": {
                "youtube": platforms.get("youtube_connection_mode", "not_connected"),
                "instagram": platforms.get("instagram_connection_mode", "not_connected"),
            },
            "profile_id": str(profile.id),
        },
        "performance_baseline": performance_baseline,
    }


def _persona_text_for_embedding(
    sections: dict[str, dict[str, Any]],
    summary_text: str,
) -> str:
    niche = sections["niche_data"]
    audience = sections["audience_data"]
    goals = sections["goals_data"]
    topics = ", ".join(niche.get("topics_of_interest", [])[:10])
    problems = ", ".join(audience.get("audience_problems", [])[:8])
    outcomes = ", ".join(audience.get("desired_outcomes", [])[:8])
    return (
        f"{summary_text}\n"
        f"Niche: {niche.get('primary_niche', '')}; "
        f"Secondary: {', '.join(niche.get('secondary_niches', []))}\n"
        f"Topics: {topics}\n"
        f"Excluded: {', '.join(niche.get('topics_to_avoid', []))}\n"
        f"Audience problems: {problems}\n"
        f"Desired outcomes: {outcomes}\n"
        f"Primary goal: {goals.get('primary_goal', '')}"
    )


def serialize_version_summary(version: PersonaVersion) -> PersonaVersionSummaryResponse:
    return PersonaVersionSummaryResponse(
        id=version.id,
        persona_id=version.persona_id,
        version_number=version.version_number,
        source_reason=version.source_reason,
        summary_text=version.summary_text,
        change_summary=version.change_summary,
        embedding_status=version.embedding_status,
        embedding_model=version.embedding_model,
        embedding_dimensions=version.embedding_dimensions,
        locked_fields_snapshot=list(version.locked_fields_snapshot or []),
        model_metadata=dict(version.model_metadata) if version.model_metadata else None,
        created_by_user_id=version.created_by_user_id,
        created_at=version.created_at,
    )


def serialize_version_detail(version: PersonaVersion) -> PersonaVersionDetailResponse:
    return PersonaVersionDetailResponse(
        id=version.id,
        persona_id=version.persona_id,
        version_number=version.version_number,
        source_reason=version.source_reason,
        summary_text=version.summary_text,
        change_summary=version.change_summary,
        embedding_status=version.embedding_status,
        embedding_model=version.embedding_model,
        embedding_dimensions=version.embedding_dimensions,
        locked_fields_snapshot=list(version.locked_fields_snapshot or []),
        model_metadata=dict(version.model_metadata) if version.model_metadata else None,
        created_by_user_id=version.created_by_user_id,
        created_at=version.created_at,
        identity_data=dict(version.identity_data or {}),
        niche_data=dict(version.niche_data or {}),
        audience_data=dict(version.audience_data or {}),
        style_data=dict(version.style_data or {}),
        personality_data=dict(version.personality_data or {}),
        constraints_data=dict(version.constraints_data or {}),
        goals_data=dict(version.goals_data or {}),
        competitors_data=dict(version.competitors_data or {}),
        performance_baseline=(
            dict(version.performance_baseline)
            if isinstance(version.performance_baseline, dict)
            else {}
        ),
        ai_refinement_diff=(
            dict(version.ai_refinement_diff) if version.ai_refinement_diff else None
        ),
    )


def serialize_active_persona(
    persona: CreatorPersona, version: PersonaVersion
) -> ActivePersonaResponse:
    return ActivePersonaResponse(
        persona_id=persona.id,
        creator_id=persona.creator_id,
        organization_id=persona.organization_id,
        workspace_id=persona.workspace_id,
        is_active=persona.is_active,
        locked_fields=list(persona.locked_fields or []),
        active_version=serialize_version_detail(version),
        updated_at=persona.updated_at,
    )


def compute_version_diff(
    from_version: PersonaVersion,
    to_version: PersonaVersion,
    *,
    locked_fields: list[str],
) -> list[PersonaDiffEntry]:
    """Compare all top-level fields across persona sections between two versions."""
    locked_set = set(locked_fields)
    diffs: list[PersonaDiffEntry] = []

    if from_version.summary_text != to_version.summary_text:
        diffs.append(
            PersonaDiffEntry(
                field_path="summary_text",
                section="summary",
                old_value=from_version.summary_text,
                new_value=to_version.summary_text,
                locked_currently="summary_text" in locked_set,
            )
        )

    for section in PERSONA_SECTION_KEYS:
        left = getattr(from_version, section) or {}
        right = getattr(to_version, section) or {}
        all_keys = sorted(set(left.keys()) | set(right.keys()))
        for key in all_keys:
            if left.get(key) != right.get(key):
                diffs.append(
                    PersonaDiffEntry(
                        field_path=f"{section}.{key}",
                        section=section,
                        old_value=left.get(key),
                        new_value=right.get(key),
                        locked_currently=_is_field_locked(locked_set, section, key),
                    )
                )
    return diffs


async def _get_locked_persona_and_active_version(
    db: AsyncSession,
    *,
    ctx: TenantContext,
) -> tuple[CreatorProfile, CreatorPersona, PersonaVersion]:
    workspace_id = _require_workspace_id(ctx)
    profile = await get_workspace_creator_profile(db, ctx=ctx)

    persona = (
        await db.execute(
            select(CreatorPersona)
            .where(
                CreatorPersona.organization_id == ctx.organization_id,
                CreatorPersona.workspace_id == workspace_id,
                CreatorPersona.creator_id == profile.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if persona is None or persona.active_version_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active creator persona not found. Complete onboarding first.",
        )

    active_version = (
        await db.execute(
            select(PersonaVersion).where(
                PersonaVersion.id == persona.active_version_id,
                PersonaVersion.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()
    if active_version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active persona version record not found.",
        )
    return profile, persona, active_version


async def get_active_persona(
    db: AsyncSession,
    *,
    ctx: TenantContext,
) -> ActivePersonaResponse:
    _, persona, version = await _get_locked_persona_and_active_version(db, ctx=ctx)
    return serialize_active_persona(persona, version)


async def preview_onboarding_persona(
    db: AsyncSession,
    *,
    ctx: TenantContext,
) -> dict[str, Any]:
    """Generate deterministic structured preview from saved onboarding state before activation."""
    workspace_id = _require_workspace_id(ctx)
    profile = await get_workspace_creator_profile(db, ctx=ctx)
    session_row = (
        await db.execute(
            select(CreatorOnboardingSession)
            .where(
                CreatorOnboardingSession.creator_id == profile.id,
                CreatorOnboardingSession.organization_id == ctx.organization_id,
                CreatorOnboardingSession.workspace_id == workspace_id,
            )
            .order_by(CreatorOnboardingSession.created_at.desc())
        )
    ).scalar_one_or_none()
    if session_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding session not found.",
        )

    sections = _compile_sections_from_onboarding(profile, session_row)
    summary_text = _build_deterministic_summary(sections)
    persona = (
        await db.execute(
            select(CreatorPersona).where(
                CreatorPersona.creator_id == profile.id,
                CreatorPersona.organization_id == ctx.organization_id,
            )
        )
    ).scalar_one_or_none()

    return {
        "creator_id": str(profile.id),
        "onboarding_status": profile.onboarding_status,
        "summary_text": summary_text,
        "locked_fields": list(persona.locked_fields) if persona else [],
        **sections,
    }


async def complete_onboarding_transactional(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    gateway: AIModelGateway,
    idempotency_key: str,
    locked_fields: list[str],
    use_ai_summary: bool,
) -> CompleteOnboardingResponse:
    """Complete onboarding idempotently and create immutable PersonaVersion v1."""
    workspace_id = _require_workspace_id(ctx)
    profile = await get_workspace_creator_profile(db, ctx=ctx, lock_for_update=True)
    _assert_creator_mutation_access(ctx, profile)

    session_row = (
        await db.execute(
            select(CreatorOnboardingSession)
            .where(
                CreatorOnboardingSession.creator_id == profile.id,
                CreatorOnboardingSession.organization_id == ctx.organization_id,
                CreatorOnboardingSession.workspace_id == workspace_id,
            )
            .order_by(CreatorOnboardingSession.created_at.desc())
            .with_for_update()
        )
    ).scalar_one_or_none()
    if session_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Onboarding session has not been started.",
        )

    # Strict idempotency check: repeated completion request returns existing Persona v1
    existing_persona = (
        await db.execute(
            select(CreatorPersona)
            .where(
                CreatorPersona.creator_id == profile.id,
                CreatorPersona.organization_id == ctx.organization_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    if existing_persona is not None and existing_persona.active_version_id is not None:
        active_ver = (
            await db.execute(
                select(PersonaVersion).where(
                    PersonaVersion.id == existing_persona.active_version_id
                )
            )
        ).scalar_one()
        return CompleteOnboardingResponse(
            already_completed=True,
            creator_profile=serialize_creator_profile(profile),
            persona=serialize_active_persona(existing_persona, active_ver),
            ai_gateway_note=(
                "Onboarding was already completed; returning existing active persona."
            ),
        )

    sections = _compile_sections_from_onboarding(profile, session_row)
    summary_text = _build_deterministic_summary(sections)
    model_metadata: dict[str, Any] = {
        "provider": "deterministic",
        "mode": "deterministic_compiler",
        "cloud_ai_enabled": False,
    }
    ai_note: str | None = None

    if use_ai_summary:
        try:
            proposal, telemetry = await gateway.generate_persona_refinement(
                persona_context=sections,
                locked_fields=_normalize_lock_paths(locked_fields),
                correlation_id=ctx.user.correlation_id,
            )
            summary_text = proposal.summary_text
            model_metadata = telemetry.model_dump(mode="json")
        except (AIGatewayUnavailableError, AIOutputValidationError) as exc:
            ai_note = f"Local Ollama summary skipped ({exc}); used deterministic persona compiler."
            model_metadata["fallback_reason"] = str(exc)

    embed_input = _persona_text_for_embedding(sections, summary_text)
    embed_result = await gateway.embed_text(
        embed_input,
        correlation_id=ctx.user.correlation_id,
    )
    if embed_result.status != "generated" and ai_note is None:
        ai_note = (
            f"Persona activated with embedding status '{embed_result.status}'. "
            "No cloud embedding fallback used."
        )

    normalized_locks = _normalize_lock_paths(locked_fields)
    if existing_persona is None:
        existing_persona = CreatorPersona(
            organization_id=ctx.organization_id,
            workspace_id=workspace_id,
            creator_id=profile.id,
            locked_fields=normalized_locks,
            is_active=True,
        )
        db.add(existing_persona)
        await db.flush()
        await db.refresh(existing_persona)

    version_1 = PersonaVersion(
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        persona_id=existing_persona.id,
        version_number=1,
        onboarding_raw=dict(session_row.step_payloads or {}),
        identity_data=sections["identity_data"],
        niche_data=sections["niche_data"],
        audience_data=sections["audience_data"],
        style_data=sections["style_data"],
        personality_data=sections["personality_data"],
        constraints_data=sections["constraints_data"],
        goals_data=sections["goals_data"],
        competitors_data=sections["competitors_data"],
        performance_baseline=sections["performance_baseline"],
        locked_fields_snapshot=normalized_locks,
        summary_text=summary_text,
        change_summary="Initial Persona v1 compiled from creator onboarding",
        source_reason="ONBOARDING",
        model_metadata=model_metadata,
        embedding=embed_result.vector,
        embedding_model=embed_result.model_name,
        embedding_dimensions=embed_result.dimensions,
        embedding_status=embed_result.status,
        created_by_user_id=ctx.user.user_id,
    )
    db.add(version_1)
    await db.flush()
    await db.refresh(version_1)

    now = datetime.now(UTC)
    existing_persona.active_version_id = version_1.id
    existing_persona.locked_fields = normalized_locks
    existing_persona.is_active = True

    session_row.status = "completed"
    session_row.completion_idempotency_key = idempotency_key
    session_row.current_step = 9
    completed = sorted(set(session_row.completed_steps or []) | {1, 2, 3, 4, 5, 6, 7, 8, 9})
    session_row.completed_steps = completed
    session_row.last_saved_at = now

    profile.onboarding_status = "completed"
    profile.current_step = 9
    profile.onboarding_completed_at = now

    await db.flush()
    await db.refresh(profile)
    await db.refresh(existing_persona)

    await record_audit_event(
        db,
        action="persona.activated",
        resource_type="creator_persona",
        resource_id=str(existing_persona.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={
            "creator_id": str(profile.id),
            "version_number": 1,
            "embedding_status": embed_result.status,
            "locked_fields_count": len(normalized_locks),
        },
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )

    response = CompleteOnboardingResponse(
        already_completed=False,
        creator_profile=serialize_creator_profile(profile),
        persona=serialize_active_persona(existing_persona, version_1),
        ai_gateway_note=ai_note,
    )
    await db.commit()
    return response


async def _next_version_number(db: AsyncSession, persona_id: uuid.UUID) -> int:
    versions = (
        await db.execute(
            select(PersonaVersion.version_number)
            .where(PersonaVersion.persona_id == persona_id)
            .order_by(PersonaVersion.version_number.desc())
        )
    ).scalars().all()
    return (versions[0] if versions else 0) + 1


async def edit_persona_create_version(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    gateway: AIModelGateway,
    payload: EditPersonaRequest,
) -> ActivePersonaResponse:
    """Create a new immutable MANUAL PersonaVersion without modifying historical versions."""
    profile, persona, active = await _get_locked_persona_and_active_version(db, ctx=ctx)
    _assert_creator_mutation_access(ctx, profile)

    next_ver_num = await _next_version_number(db, persona.id)
    sections = {
        section: copy.deepcopy(getattr(active, section) or {})
        for section in PERSONA_SECTION_KEYS
    }

    for section in PERSONA_SECTION_KEYS:
        update_val = getattr(payload, section)
        if update_val is not None:
            merged = dict(sections[section])
            merged.update(update_val)
            sections[section] = merged

    summary_text = (
        payload.summary_text.strip()
        if payload.summary_text
        else _build_deterministic_summary(sections)
    )
    embed_result = await gateway.embed_text(
        _persona_text_for_embedding(sections, summary_text),
        correlation_id=ctx.user.correlation_id,
    )

    new_version = PersonaVersion(
        organization_id=ctx.organization_id,
        workspace_id=persona.workspace_id,
        persona_id=persona.id,
        version_number=next_ver_num,
        onboarding_raw=dict(active.onboarding_raw or {}),
        identity_data=sections["identity_data"],
        niche_data=sections["niche_data"],
        audience_data=sections["audience_data"],
        style_data=sections["style_data"],
        personality_data=sections["personality_data"],
        constraints_data=sections["constraints_data"],
        goals_data=sections["goals_data"],
        competitors_data=sections["competitors_data"],
        performance_baseline=dict(active.performance_baseline or {}),
        locked_fields_snapshot=list(persona.locked_fields or []),
        summary_text=summary_text,
        change_summary=payload.change_summary or f"Manual persona edit (v{next_ver_num})",
        source_reason="MANUAL",
        model_metadata={"provider": "manual_editor"},
        embedding=embed_result.vector,
        embedding_model=embed_result.model_name,
        embedding_dimensions=embed_result.dimensions,
        embedding_status=embed_result.status,
        created_by_user_id=ctx.user.user_id,
    )
    db.add(new_version)
    await db.flush()
    await db.refresh(new_version)

    persona.active_version_id = new_version.id
    await db.flush()
    await db.refresh(persona)

    await record_audit_event(
        db,
        action="persona.updated",
        resource_type="creator_persona",
        resource_id=str(persona.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={
            "version_number": next_ver_num,
            "source_reason": "MANUAL",
        },
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    result = serialize_active_persona(persona, new_version)
    await db.commit()
    return result


async def lock_persona_fields(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    fields: list[str],
) -> ActivePersonaResponse:
    profile, persona, active = await _get_locked_persona_and_active_version(db, ctx=ctx)
    _assert_creator_mutation_access(ctx, profile)

    updated_locks = _normalize_lock_paths(list(persona.locked_fields or []) + fields)
    persona.locked_fields = updated_locks
    await db.flush()
    await db.refresh(persona)

    await record_audit_event(
        db,
        action="persona.locked",
        resource_type="creator_persona",
        resource_id=str(persona.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={
            "fields_added": _normalize_lock_paths(fields),
            "total_locked": len(updated_locks),
        },
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    result = serialize_active_persona(persona, active)
    await db.commit()
    return result


async def unlock_persona_fields(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    fields: list[str],
) -> ActivePersonaResponse:
    profile, persona, active = await _get_locked_persona_and_active_version(db, ctx=ctx)
    _assert_creator_mutation_access(ctx, profile)

    remove_set = set(_normalize_lock_paths(fields))
    updated_locks = [f for f in (persona.locked_fields or []) if f not in remove_set]
    persona.locked_fields = updated_locks
    await db.flush()
    await db.refresh(persona)

    await record_audit_event(
        db,
        action="persona.unlocked",
        resource_type="creator_persona",
        resource_id=str(persona.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={"fields_removed": sorted(remove_set), "total_locked": len(updated_locks)},
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    result = serialize_active_persona(persona, active)
    await db.commit()
    return result


async def list_persona_history(
    db: AsyncSession,
    *,
    ctx: TenantContext,
) -> list[PersonaVersionSummaryResponse]:
    _, persona, _ = await _get_locked_persona_and_active_version(db, ctx=ctx)
    versions = (
        await db.execute(
            select(PersonaVersion)
            .where(
                PersonaVersion.persona_id == persona.id,
                PersonaVersion.organization_id == ctx.organization_id,
            )
            .order_by(PersonaVersion.version_number.desc())
        )
    ).scalars().all()
    return [serialize_version_summary(v) for v in versions]


async def compare_persona_versions(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    from_version_number: int,
    to_version_number: int,
) -> PersonaCompareResponse:
    _, persona, _ = await _get_locked_persona_and_active_version(db, ctx=ctx)
    rows = (
        await db.execute(
            select(PersonaVersion).where(
                PersonaVersion.persona_id == persona.id,
                PersonaVersion.organization_id == ctx.organization_id,
                PersonaVersion.version_number.in_([from_version_number, to_version_number]),
            )
        )
    ).scalars().all()
    by_num = {row.version_number: row for row in rows}
    if from_version_number not in by_num or to_version_number not in by_num:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both requested persona versions do not exist.",
        )

    changes = compute_version_diff(
        by_num[from_version_number],
        by_num[to_version_number],
        locked_fields=list(persona.locked_fields or []),
    )
    return PersonaCompareResponse(
        persona_id=persona.id,
        from_version=from_version_number,
        to_version=to_version_number,
        changes=changes,
    )


async def rollback_persona_version(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    gateway: AIModelGateway,
    payload: RollbackPersonaRequest,
) -> ActivePersonaResponse:
    """Restore an earlier PersonaVersion into a NEW immutable version preserving locked fields."""
    profile, persona, active = await _get_locked_persona_and_active_version(db, ctx=ctx)
    _assert_creator_mutation_access(ctx, profile)

    target = (
        await db.execute(
            select(PersonaVersion).where(
                PersonaVersion.persona_id == persona.id,
                PersonaVersion.organization_id == ctx.organization_id,
                PersonaVersion.version_number == payload.target_version_number,
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Persona version v{payload.target_version_number} not found.",
        )

    locked_set = set(persona.locked_fields or [])
    sections: dict[str, dict[str, Any]] = {}
    for section in PERSONA_SECTION_KEYS:
        restored_sec = copy.deepcopy(getattr(target, section) or {})
        current_sec = getattr(active, section) or {}
        if section in locked_set:
            restored_sec = copy.deepcopy(current_sec)
        else:
            for key, cur_val in current_sec.items():
                if _is_field_locked(locked_set, section, key):
                    restored_sec[key] = copy.deepcopy(cur_val)
        sections[section] = restored_sec

    summary_text = (
        active.summary_text
        if "summary_text" in locked_set
        else (target.summary_text or _build_deterministic_summary(sections))
    )
    next_ver_num = await _next_version_number(db, persona.id)
    embed_result = await gateway.embed_text(
        _persona_text_for_embedding(sections, summary_text or ""),
        correlation_id=ctx.user.correlation_id,
    )

    rollback_ver = PersonaVersion(
        organization_id=ctx.organization_id,
        workspace_id=persona.workspace_id,
        persona_id=persona.id,
        version_number=next_ver_num,
        onboarding_raw=dict(target.onboarding_raw or {}),
        identity_data=sections["identity_data"],
        niche_data=sections["niche_data"],
        audience_data=sections["audience_data"],
        style_data=sections["style_data"],
        personality_data=sections["personality_data"],
        constraints_data=sections["constraints_data"],
        goals_data=sections["goals_data"],
        competitors_data=sections["competitors_data"],
        performance_baseline=dict(active.performance_baseline or {}),
        locked_fields_snapshot=list(persona.locked_fields or []),
        summary_text=summary_text,
        change_summary=(
            payload.change_summary
            or f"Rolled back to v{target.version_number} (locked fields preserved)"
        ),
        source_reason="ROLLBACK",
        model_metadata={"restored_from_version": target.version_number},
        embedding=embed_result.vector,
        embedding_model=embed_result.model_name,
        embedding_dimensions=embed_result.dimensions,
        embedding_status=embed_result.status,
        created_by_user_id=ctx.user.user_id,
    )
    db.add(rollback_ver)
    await db.flush()
    await db.refresh(rollback_ver)

    persona.active_version_id = rollback_ver.id
    await db.flush()
    await db.refresh(persona)

    await record_audit_event(
        db,
        action="persona.rolled_back",
        resource_type="creator_persona",
        resource_id=str(persona.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={
            "restored_from_version": target.version_number,
            "new_version_number": next_ver_num,
            "locked_fields_preserved": list(persona.locked_fields or []),
        },
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    result = serialize_active_persona(persona, rollback_ver)
    await db.commit()
    return result


async def request_ai_refinement_preview(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    gateway: AIModelGateway,
) -> AIRefinementPreviewResponse:
    """Request persona refinement proposal from local Ollama via AIModelGateway."""
    profile, persona, active = await _get_locked_persona_and_active_version(db, ctx=ctx)
    _assert_creator_mutation_access(ctx, profile)

    locked_list = list(persona.locked_fields or [])
    locked_set = set(locked_list)
    persona_context = {
        "summary_text": active.summary_text,
        **{section: getattr(active, section) or {} for section in PERSONA_SECTION_KEYS},
    }

    try:
        proposal, telemetry = await gateway.generate_persona_refinement(
            persona_context=persona_context,
            locked_fields=locked_list,
            correlation_id=ctx.user.correlation_id,
        )
    except (AIGatewayUnavailableError, AIOutputValidationError) as exc:
        return AIRefinementPreviewResponse(
            available=False,
            model_name=gateway.resolve_model(AITaskProfile.GENERAL_REASONING),
            prompt_version="persona-refine.v1",
            summary_text=None,
            proposed_changes=[],
            ignored_locked_fields=locked_list,
            rationale=[],
            telemetry={
                "provider": "ollama",
                "status": "unavailable",
                "detail": str(exc),
                "cloud_ai_enabled": False,
            },
            fallback_notice=(
                "Local Ollama refinement is currently unavailable. Your persona remains active and "
                "editable manually; paid cloud AI fallback is disabled."
            ),
        )

    proposed_changes: list[PersonaDiffEntry] = []
    ignored_locks: list[str] = []

    if proposal.summary_text != active.summary_text:
        if "summary_text" in locked_set:
            ignored_locks.append("summary_text")
        else:
            proposed_changes.append(
                PersonaDiffEntry(
                    field_path="summary_text",
                    section="summary",
                    old_value=active.summary_text,
                    new_value=proposal.summary_text,
                    locked_currently=False,
                )
            )

    for section, updates in proposal.proposed_updates.items():
        if section not in PERSONA_SECTION_KEYS or not isinstance(updates, dict):
            continue
        current_sec = getattr(active, section) or {}
        for key, new_val in updates.items():
            if _is_field_locked(locked_set, section, key):
                ignored_locks.append(f"{section}.{key}")
                continue
            if current_sec.get(key) != new_val:
                proposed_changes.append(
                    PersonaDiffEntry(
                        field_path=f"{section}.{key}",
                        section=section,
                        old_value=current_sec.get(key),
                        new_value=new_val,
                        locked_currently=False,
                    )
                )

    return AIRefinementPreviewResponse(
        available=True,
        model_name=telemetry.model_name,
        prompt_version=telemetry.prompt_version,
        summary_text=None if "summary_text" in locked_set else proposal.summary_text,
        proposed_changes=proposed_changes,
        ignored_locked_fields=sorted(set(ignored_locks)),
        rationale=proposal.rationale,
        telemetry=telemetry.model_dump(mode="json"),
        fallback_notice=None,
    )


async def approve_ai_refinement(
    db: AsyncSession,
    *,
    ctx: TenantContext,
    gateway: AIModelGateway,
    payload: ApproveAIRefinementRequest,
) -> ActivePersonaResponse:
    """Persist approved AI refinement into a new immutable AI_REFINED version honoring locks."""
    profile, persona, active = await _get_locked_persona_and_active_version(db, ctx=ctx)
    _assert_creator_mutation_access(ctx, profile)

    locked_set = set(persona.locked_fields or [])
    sections = {
        section: copy.deepcopy(getattr(active, section) or {})
        for section in PERSONA_SECTION_KEYS
    }
    applied_diff: dict[str, Any] = {}
    blocked_locked_fields: list[str] = []

    for section, updates in payload.proposed_updates.items():
        if section not in PERSONA_SECTION_KEYS or not isinstance(updates, dict):
            continue
        for key, new_val in updates.items():
            if _is_field_locked(locked_set, section, key):
                blocked_locked_fields.append(f"{section}.{key}")
                continue
            if sections[section].get(key) != new_val:
                applied_diff[f"{section}.{key}"] = {
                    "old": sections[section].get(key),
                    "new": new_val,
                }
                sections[section][key] = new_val

    summary_text = active.summary_text
    if payload.summary_text and "summary_text" not in locked_set:
        if payload.summary_text.strip() != active.summary_text:
            applied_diff["summary_text"] = {
                "old": active.summary_text,
                "new": payload.summary_text.strip(),
            }
            summary_text = payload.summary_text.strip()
    elif payload.summary_text and "summary_text" in locked_set:
        blocked_locked_fields.append("summary_text")

    next_ver_num = await _next_version_number(db, persona.id)
    embed_result = await gateway.embed_text(
        _persona_text_for_embedding(sections, summary_text or ""),
        correlation_id=ctx.user.correlation_id,
    )

    ai_version = PersonaVersion(
        organization_id=ctx.organization_id,
        workspace_id=persona.workspace_id,
        persona_id=persona.id,
        version_number=next_ver_num,
        onboarding_raw=dict(active.onboarding_raw or {}),
        identity_data=sections["identity_data"],
        niche_data=sections["niche_data"],
        audience_data=sections["audience_data"],
        style_data=sections["style_data"],
        personality_data=sections["personality_data"],
        constraints_data=sections["constraints_data"],
        goals_data=sections["goals_data"],
        competitors_data=sections["competitors_data"],
        performance_baseline=dict(active.performance_baseline or {}),
        locked_fields_snapshot=list(persona.locked_fields or []),
        summary_text=summary_text,
        change_summary=payload.change_summary or "Approved AI refinement",
        source_reason="AI_REFINED",
        model_metadata=payload.telemetry or {"provider": "ollama", "approved_by_user": True},
        ai_refinement_diff={
            "applied": applied_diff,
            "blocked_locked_fields": sorted(set(blocked_locked_fields)),
        },
        embedding=embed_result.vector,
        embedding_model=embed_result.model_name,
        embedding_dimensions=embed_result.dimensions,
        embedding_status=embed_result.status,
        created_by_user_id=ctx.user.user_id,
    )
    db.add(ai_version)
    await db.flush()
    await db.refresh(ai_version)

    persona.active_version_id = ai_version.id
    await db.flush()
    await db.refresh(persona)

    await record_audit_event(
        db,
        action="persona.ai_refined",
        resource_type="creator_persona",
        resource_id=str(persona.id),
        organization_id=ctx.organization_id,
        actor_user_id=ctx.user.user_id,
        metadata={
            "version_number": next_ver_num,
            "applied_fields_count": len(applied_diff),
            "blocked_locked_fields": sorted(set(blocked_locked_fields)),
        },
        correlation_id=ctx.user.correlation_id,
        raw_ip=ctx.user.client_ip,
    )
    result = serialize_active_persona(persona, ai_version)
    await db.commit()
    return result
