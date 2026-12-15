"""Pydantic v2 schemas for Consolidated Phase 1 Creator Onboarding and Persona Engine."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

OnboardingStepKey = Literal[
    "welcome",
    "creator-info",
    "niche",
    "audience",
    "content-preferences",
    "platforms",
    "goals",
]

PlatformName = Literal[
    "youtube",
    "instagram",
    "tiktok",
    "x",
    "linkedin",
    "podcast",
    "newsletter",
    "other",
]

KnowledgeLevel = Literal["beginner", "intermediate", "advanced", "mixed"]
CapacityLevel = Literal["solo_minimal", "part_time", "dedicated", "studio_team"]
BudgetTier = Literal["zero_budget", "lean", "growth", "production_studio"]
PersonaSourceReason = Literal["ONBOARDING", "MANUAL", "AI_REFINED", "ROLLBACK"]
EmbeddingStatus = Literal["pending", "generated", "unavailable", "dimension_mismatch"]

MAX_SECONDARY_NICHES = 5


def _clean_tag_list(values: list[str], *, max_items: int = 30) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in values:
        item = raw.strip()
        if not item:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item[:80])
        if len(cleaned) >= max_items:
            break
    return cleaned


class CreatorInfoStepData(BaseModel):
    """Screen 2 — Creator Identity & Platform Presence."""

    creator_name: str = Field(min_length=2, max_length=150)
    brand_name: str | None = Field(default=None, max_length=150)
    primary_language: str = Field(min_length=2, max_length=40)
    secondary_languages: list[str] = Field(default_factory=list, max_length=10)
    country_code: str = Field(min_length=2, max_length=10)
    target_geographies: list[str] = Field(min_length=1, max_length=20)
    primary_content_platform: PlatformName = "youtube"
    active_platforms: list[PlatformName] = Field(min_length=1, max_length=8)
    instagram_username: str | None = Field(default=None, max_length=100)
    youtube_channel_handle: str | None = Field(default=None, max_length=120)

    @field_validator("secondary_languages", "target_geographies")
    @classmethod
    def clean_lists(cls, value: list[str]) -> list[str]:
        return _clean_tag_list(value, max_items=20)

    @field_validator("instagram_username")
    @classmethod
    def normalize_ig_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip().lstrip("@")
        return stripped or None


class NicheStepData(BaseModel):
    """Screen 3 — Niche Selection & Hard Content Restrictions."""

    primary_niche: str = Field(min_length=2, max_length=120)
    secondary_niches: list[str] = Field(default_factory=list, max_length=MAX_SECONDARY_NICHES)
    topics_of_interest: list[str] = Field(min_length=1, max_length=30)
    topics_to_avoid: list[str] = Field(default_factory=list, max_length=30)
    areas_of_expertise: list[str] = Field(min_length=1, max_length=25)
    preferred_categories: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("secondary_niches")
    @classmethod
    def enforce_max_five_secondary_niches(cls, value: list[str]) -> list[str]:
        cleaned = _clean_tag_list(value, max_items=10)
        if len(cleaned) > MAX_SECONDARY_NICHES:
            raise ValueError(f"At most {MAX_SECONDARY_NICHES} secondary niches are allowed.")
        return cleaned

    @field_validator(
        "topics_of_interest",
        "topics_to_avoid",
        "areas_of_expertise",
        "preferred_categories",
    )
    @classmethod
    def clean_niche_tags(cls, value: list[str]) -> list[str]:
        return _clean_tag_list(value, max_items=30)


class AudienceStepData(BaseModel):
    """Screen 4 — Audience Definition."""

    target_age_groups: list[str] = Field(min_length=1, max_length=10)
    audience_geographies: list[str] = Field(min_length=1, max_length=20)
    audience_languages: list[str] = Field(min_length=1, max_length=15)
    audience_interests: list[str] = Field(min_length=1, max_length=30)
    audience_knowledge_level: KnowledgeLevel = "intermediate"
    audience_problems: list[str] = Field(min_length=1, max_length=20)
    desired_outcomes: list[str] = Field(min_length=1, max_length=20)

    @field_validator(
        "target_age_groups",
        "audience_geographies",
        "audience_languages",
        "audience_interests",
        "audience_problems",
        "desired_outcomes",
    )
    @classmethod
    def clean_audience_lists(cls, value: list[str]) -> list[str]:
        return _clean_tag_list(value, max_items=30)


class ContentStylePriority(BaseModel):
    """Priority score 1 (low) to 5 (highest) for an approved content style."""

    style: Literal[
        "educational",
        "entertainment",
        "storytelling",
        "news",
        "tutorials",
        "commentary",
        "reviews",
        "product_demonstrations",
        "interviews",
    ]
    priority: int = Field(ge=1, le=5)


class CreatorPersonalityData(BaseModel):
    """Screen 5B — Creator Voice & Personality."""

    communication_style: str = Field(min_length=2, max_length=120)
    humor_preference: Literal["none", "subtle", "dry_wit", "high_energy", "satirical"] = "subtle"
    storytelling_style: str = Field(min_length=2, max_length=120)
    technical_depth: Literal["accessible", "balanced", "deep_dive"] = "balanced"
    preferred_hooks: list[str] = Field(min_length=1, max_length=15)
    emotional_tone: str = Field(min_length=2, max_length=120)
    presentation_preferences: list[str] = Field(min_length=1, max_length=15)
    content_values: list[str] = Field(min_length=1, max_length=15)

    @field_validator("preferred_hooks", "presentation_preferences", "content_values")
    @classmethod
    def clean_personality_lists(cls, value: list[str]) -> list[str]:
        return _clean_tag_list(value, max_items=15)


class ProductionConstraintsData(BaseModel):
    """Screen 5C — Realistic Production Capacity Constraints."""

    videos_per_week: int = Field(ge=1, le=35)
    avg_video_length_minutes: int = Field(ge=1, le=180)
    editing_capacity: CapacityLevel = "part_time"
    research_capacity: CapacityLevel = "part_time"
    available_equipment: list[str] = Field(default_factory=list, max_length=20)
    team_size: int = Field(ge=1, le=100)
    production_budget_tier: BudgetTier = "lean"

    @field_validator("available_equipment")
    @classmethod
    def clean_equipment(cls, value: list[str]) -> list[str]:
        return _clean_tag_list(value, max_items=20)


class ContentPreferencesStepData(BaseModel):
    """Screen 5 — Combined Style Priorities, Personality, and Production Constraints."""

    content_styles: list[ContentStylePriority] = Field(min_length=1, max_length=9)
    personality: CreatorPersonalityData
    production_constraints: ProductionConstraintsData


class CompetitorReference(BaseModel):
    """Creator or channel inspiration entry."""

    name: str = Field(min_length=1, max_length=120)
    platform: PlatformName = "youtube"
    handle_or_url: str = Field(min_length=2, max_length=300)
    notes: str | None = Field(default=None, max_length=500)


class ImportedContentMetricRow(BaseModel):
    """Validated manual analytics row without fabricated engagement values."""

    title: str = Field(min_length=1, max_length=240)
    platform: str | None = Field(default=None, max_length=40)
    published_at: str | None = Field(default=None, max_length=50)
    views: int | None = Field(default=None, ge=0)
    likes: int | None = Field(default=None, ge=0)
    comments: int | None = Field(default=None, ge=0)
    shares: int | None = Field(default=None, ge=0)
    watch_time_minutes: float | None = Field(default=None, ge=0.0)


class ManualAnalyticsImportSummary(BaseModel):
    """Validated summary produced from user-uploaded CSV or JSON analytics."""

    source_format: Literal["csv", "json"]
    file_name: str
    row_count: int
    detected_columns: list[str]
    column_mapping: dict[str, str]
    observed_totals: dict[str, int | float | None]
    sample_rows: list[ImportedContentMetricRow]
    is_observed_data: Literal[True] = True
    warnings: list[str] = Field(default_factory=list)


class PlatformsStepData(BaseModel):
    """Screen 6 — Platform Connections (status), Manual Import, and Competitors."""

    youtube_connection_mode: Literal["not_connected", "manual_import_only"] = "not_connected"
    instagram_connection_mode: Literal["not_connected", "manual_import_only"] = "not_connected"
    competitors: list[CompetitorReference] = Field(default_factory=list, max_length=20)
    manual_import_summary: ManualAnalyticsImportSummary | None = None


class RankedGoal(BaseModel):
    """Secondary goal with rank 1 (highest priority)."""

    goal: Literal[
        "follower_growth",
        "engagement",
        "brand_partnerships",
        "lead_generation",
        "product_sales",
        "community_building",
        "authority_building",
    ]
    rank: int = Field(ge=1, le=7)


class GoalsStepData(BaseModel):
    """Screen 7 — Creator Growth Goals."""

    primary_goal: Literal[
        "follower_growth",
        "engagement",
        "brand_partnerships",
        "lead_generation",
        "product_sales",
        "community_building",
        "authority_building",
    ]
    secondary_goals: list[RankedGoal] = Field(default_factory=list, max_length=7)
    target_horizon_months: int = Field(ge=1, le=60, default=6)
    custom_goal_notes: str | None = Field(default=None, max_length=1000)


class CreateCreatorProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    creator_name: str = Field(min_length=2, max_length=150)
    brand_name: str | None = Field(default=None, max_length=150)
    primary_language: str = Field(default="English", min_length=2, max_length=40)
    secondary_languages: list[str] = Field(default_factory=list, max_length=10)
    country_code: str = Field(default="IN", min_length=2, max_length=10)
    target_geographies: list[str] = Field(default_factory=lambda: ["India"], min_length=1)
    primary_platform: PlatformName = "youtube"
    active_platforms: list[PlatformName] = Field(default=["youtube"])
    instagram_username: str | None = Field(default=None, max_length=100)
    youtube_channel_handle: str | None = Field(default=None, max_length=120)


class UpdateCreatorProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    creator_name: str | None = Field(default=None, min_length=2, max_length=150)
    brand_name: str | None = Field(default=None, max_length=150)
    primary_language: str | None = Field(default=None, min_length=2, max_length=40)
    secondary_languages: list[str] | None = Field(default=None, max_length=10)
    country_code: str | None = Field(default=None, min_length=2, max_length=10)
    target_geographies: list[str] | None = Field(default=None, max_length=20)
    primary_platform: PlatformName | None = None
    active_platforms: list[PlatformName] | None = Field(default=None, max_length=8)
    instagram_username: str | None = Field(default=None, max_length=100)
    youtube_channel_handle: str | None = Field(default=None, max_length=120)


class CreatorProfileResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    brand_name: str | None
    primary_language: str
    secondary_languages: list[str]
    country_code: str
    target_geographies: list[str]
    primary_platform: str
    active_platforms: list[str]
    instagram_username: str | None
    youtube_channel_handle: str | None
    onboarding_status: Literal["not_started", "in_progress", "completed"]
    current_step: int
    onboarding_completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class StartOnboardingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    creator_profile_id: uuid.UUID | None = None
    initial_creator_name: str | None = Field(default=None, min_length=2, max_length=150)


class SaveOnboardingStepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_key: OnboardingStepKey
    payload: dict[str, Any] = Field(default_factory=dict)
    mark_completed: bool = True


class OnboardingStepValidationResponse(BaseModel):
    step_key: OnboardingStepKey
    valid: bool
    normalized_payload: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)


class OnboardingProgressResponse(BaseModel):
    session_id: uuid.UUID
    creator_id: uuid.UUID
    organization_id: uuid.UUID
    workspace_id: uuid.UUID
    status: Literal["in_progress", "completed"]
    current_step: int
    completed_steps: list[int]
    step_payloads: dict[str, Any]
    manual_import_baseline: dict[str, Any] | None
    last_saved_at: datetime
    updated_at: datetime


class CompleteOnboardingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=8, max_length=128)
    locked_fields: list[str] = Field(default_factory=list, max_length=32)
    use_ai_summary: bool = False


class PlatformEligibilityInfo(BaseModel):
    platform: Literal["youtube", "instagram"]
    oauth_available_in_phase: Literal[False] = False
    connection_status: Literal["not_connected", "manual_import_only"]
    eligibility_note: str
    supported_in_current_phase: list[str]


class PersonaVersionSummaryResponse(BaseModel):
    id: uuid.UUID
    persona_id: uuid.UUID
    version_number: int
    source_reason: PersonaSourceReason
    summary_text: str | None
    change_summary: str | None
    embedding_status: EmbeddingStatus
    embedding_model: str | None
    embedding_dimensions: int | None
    locked_fields_snapshot: list[str]
    model_metadata: dict[str, Any] | None
    created_by_user_id: uuid.UUID | None
    created_at: datetime


class PersonaVersionDetailResponse(PersonaVersionSummaryResponse):
    identity_data: dict[str, Any]
    niche_data: dict[str, Any]
    audience_data: dict[str, Any]
    style_data: dict[str, Any]
    personality_data: dict[str, Any]
    constraints_data: dict[str, Any]
    goals_data: dict[str, Any]
    competitors_data: dict[str, Any]
    performance_baseline: dict[str, Any]
    ai_refinement_diff: dict[str, Any] | None


class ActivePersonaResponse(BaseModel):
    persona_id: uuid.UUID
    creator_id: uuid.UUID
    organization_id: uuid.UUID
    workspace_id: uuid.UUID
    is_active: bool
    locked_fields: list[str]
    active_version: PersonaVersionDetailResponse
    updated_at: datetime


class CompleteOnboardingResponse(BaseModel):
    already_completed: bool
    creator_profile: CreatorProfileResponse
    persona: ActivePersonaResponse
    ai_gateway_note: str | None = None


class EditPersonaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity_data: dict[str, Any] | None = None
    niche_data: dict[str, Any] | None = None
    audience_data: dict[str, Any] | None = None
    style_data: dict[str, Any] | None = None
    personality_data: dict[str, Any] | None = None
    constraints_data: dict[str, Any] | None = None
    goals_data: dict[str, Any] | None = None
    competitors_data: dict[str, Any] | None = None
    summary_text: str | None = Field(default=None, min_length=10, max_length=2500)
    change_summary: str | None = Field(default=None, max_length=300)


class LockFieldsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: list[str] = Field(min_length=1, max_length=50)


class PersonaDiffEntry(BaseModel):
    field_path: str
    section: str
    old_value: Any
    new_value: Any
    locked_currently: bool


class PersonaCompareResponse(BaseModel):
    persona_id: uuid.UUID
    from_version: int
    to_version: int
    changes: list[PersonaDiffEntry]


class RollbackPersonaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_version_number: int = Field(ge=1)
    change_summary: str | None = Field(default=None, max_length=300)


class AIRefinementPreviewResponse(BaseModel):
    available: bool
    model_name: str
    prompt_version: str
    summary_text: str | None = None
    proposed_changes: list[PersonaDiffEntry] = Field(default_factory=list)
    ignored_locked_fields: list[str] = Field(default_factory=list)
    rationale: list[str] = Field(default_factory=list)
    telemetry: dict[str, Any]
    fallback_notice: str | None = None


class ApproveAIRefinementRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary_text: str | None = Field(default=None, min_length=10, max_length=2500)
    proposed_updates: dict[str, dict[str, Any]] = Field(default_factory=dict)
    change_summary: str | None = Field(default="Approved AI persona refinement", max_length=300)
    telemetry: dict[str, Any] | None = None
