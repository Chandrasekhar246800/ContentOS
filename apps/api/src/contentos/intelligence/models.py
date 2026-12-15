"""SQLAlchemy 2.x models for Consolidated Phase 1: Creator Onboarding & Persona Engine."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from contentos.infra.db import Base


class CreatorProfile(Base):
    __tablename__ = "creator_profiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    primary_language: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default="English"
    )
    secondary_languages: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    country_code: Mapped[str] = mapped_column(String(8), nullable=False, server_default="IN")
    target_geographies: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    primary_platform: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="YouTube"
    )
    active_platforms: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    instagram_username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    youtube_channel_handle: Mapped[str | None] = mapped_column(String(128), nullable=True)

    onboarding_status: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="not_started"
    )
    current_step: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_creator_profiles_org_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "onboarding_status IN ('not_started', 'in_progress', 'completed')",
            name="ck_creator_profiles_onboarding_status",
        ),
        CheckConstraint(
            "current_step >= 1 AND current_step <= 9",
            name="ck_creator_profiles_current_step",
        ),
        Index(
            "uq_creator_profiles_active_workspace",
            "workspace_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_creator_profiles_org_ws", "organization_id", "workspace_id"),
    )


class CreatorOnboardingSession(Base):
    __tablename__ = "creator_onboarding_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    creator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("creator_profiles.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    current_step: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    completed_steps: Mapped[list[int]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    step_payloads: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    manual_import_baseline: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    completion_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="in_progress")
    last_saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_onboarding_sessions_org_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint("creator_id", name="uq_onboarding_sessions_creator"),
        CheckConstraint(
            "status IN ('in_progress', 'completed')",
            name="ck_onboarding_sessions_status",
        ),
        CheckConstraint(
            "current_step >= 1 AND current_step <= 9",
            name="ck_onboarding_sessions_step",
        ),
        Index(
            "uq_onboarding_completion_idempotency",
            "creator_id",
            "completion_idempotency_key",
            unique=True,
            postgresql_where=text("completion_idempotency_key IS NOT NULL"),
        ),
        Index("ix_onboarding_sessions_org_ws", "organization_id", "workspace_id"),
    )


class CreatorPersona(Base):
    __tablename__ = "creator_personas"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    creator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("creator_profiles.id", ondelete="CASCADE"), nullable=False
    )
    active_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "persona_versions.id",
            name="fk_creator_personas_active_version",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    locked_fields: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_creator_personas_org_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint("creator_id", name="uq_creator_personas_creator"),
        Index("ix_creator_personas_org_ws", "organization_id", "workspace_id"),
    )


class PersonaVersion(Base):
    __tablename__ = "persona_versions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    persona_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("creator_personas.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)

    onboarding_raw: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    identity_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    niche_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    audience_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    style_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    personality_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    constraints_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    goals_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    competitors_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    performance_baseline: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    locked_fields_snapshot: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )

    summary_text: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_reason: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="MANUAL"
    )
    model_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    ai_refinement_diff: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    embedding_dimensions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    embedding_status: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="pending"
    )

    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_persona_versions_org_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "persona_id",
            "version_number",
            name="uq_persona_versions_persona_version",
        ),
        CheckConstraint(
            "source_reason IN ('ONBOARDING', 'MANUAL', 'AI_REFINED', 'ROLLBACK')",
            name="ck_persona_versions_source_reason",
        ),
        CheckConstraint(
            "embedding_status IN ('pending', 'generated', 'unavailable', 'dimension_mismatch')",
            name="ck_persona_versions_embedding_status",
        ),
        Index(
            "ix_persona_versions_org_persona",
            "organization_id",
            "persona_id",
            text("version_number DESC"),
        ),
    )
