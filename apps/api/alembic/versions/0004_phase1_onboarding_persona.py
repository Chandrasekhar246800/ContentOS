"""Consolidated Phase 1: creator profiles, onboarding sessions, personas, versions & RLS.

Revision ID: 0004_phase1_onboarding_persona
Revises: 0003_phase2_security_hardening
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_phase1_onboarding_persona"
down_revision: str | None = "0003_phase2_security_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORG_ID_EXPR = "NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_WS_ID_EXPR = "NULLIF(current_setting('app.current_workspace_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "creator_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("brand_name", sa.String(length=200), nullable=True),
        sa.Column(
            "primary_language", sa.String(length=64), nullable=False, server_default="English"
        ),
        sa.Column(
            "secondary_languages",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("country_code", sa.String(length=8), nullable=False, server_default="IN"),
        sa.Column(
            "target_geographies",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "primary_platform", sa.String(length=32), nullable=False, server_default="YouTube"
        ),
        sa.Column(
            "active_platforms",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("instagram_username", sa.String(length=100), nullable=True),
        sa.Column("youtube_channel_handle", sa.String(length=128), nullable=True),
        sa.Column(
            "onboarding_status",
            sa.String(length=32),
            nullable=False,
            server_default="not_started",
        ),
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("onboarding_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_creator_profiles_org_workspace",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "onboarding_status IN ('not_started', 'in_progress', 'completed')",
            name="ck_creator_profiles_onboarding_status",
        ),
        sa.CheckConstraint(
            "current_step >= 1 AND current_step <= 9",
            name="ck_creator_profiles_current_step",
        ),
    )
    op.create_index(
        "uq_creator_profiles_active_workspace",
        "creator_profiles",
        ["workspace_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_creator_profiles_org_ws", "creator_profiles", ["organization_id", "workspace_id"]
    )

    op.create_table(
        "creator_onboarding_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "creator_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("creator_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("current_step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "completed_steps",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "step_payloads",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("manual_import_baseline", postgresql.JSONB(), nullable=True),
        sa.Column("completion_idempotency_key", sa.String(length=128), nullable=True),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default="in_progress"
        ),
        sa.Column(
            "last_saved_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_onboarding_sessions_org_workspace",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("creator_id", name="uq_onboarding_sessions_creator"),
        sa.CheckConstraint(
            "status IN ('in_progress', 'completed')",
            name="ck_onboarding_sessions_status",
        ),
        sa.CheckConstraint(
            "current_step >= 1 AND current_step <= 9",
            name="ck_onboarding_sessions_step",
        ),
    )
    op.create_index(
        "uq_onboarding_completion_idempotency",
        "creator_onboarding_sessions",
        ["creator_id", "completion_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("completion_idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "ix_onboarding_sessions_org_ws",
        "creator_onboarding_sessions",
        ["organization_id", "workspace_id"],
    )

    op.create_table(
        "creator_personas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "creator_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("creator_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("active_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "locked_fields",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_creator_personas_org_workspace",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("creator_id", name="uq_creator_personas_creator"),
    )
    op.create_index(
        "ix_creator_personas_org_ws", "creator_personas", ["organization_id", "workspace_id"]
    )

    op.create_table(
        "persona_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "persona_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("creator_personas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column(
            "onboarding_raw",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "identity_data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "niche_data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "audience_data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "style_data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "personality_data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "constraints_data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "goals_data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "competitors_data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "performance_baseline",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "locked_fields_snapshot",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("summary_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("change_summary", sa.Text(), nullable=True),
        sa.Column("source_reason", sa.String(length=32), nullable=False, server_default="MANUAL"),
        sa.Column(
            "model_metadata",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("ai_refinement_diff", postgresql.JSONB(), nullable=True),
        sa.Column("embedding_model", sa.String(length=128), nullable=True),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
        sa.Column(
            "embedding_status", sa.String(length=32), nullable=False, server_default="pending"
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_persona_versions_org_workspace",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "persona_id", "version_number", name="uq_persona_versions_persona_version"
        ),
        sa.CheckConstraint(
            "source_reason IN ('ONBOARDING', 'MANUAL', 'AI_REFINED', 'ROLLBACK')",
            name="ck_persona_versions_source_reason",
        ),
        sa.CheckConstraint(
            "embedding_status IN ('pending', 'generated', 'unavailable', 'dimension_mismatch')",
            name="ck_persona_versions_embedding_status",
        ),
    )
    op.execute("ALTER TABLE persona_versions ADD COLUMN embedding vector(1536)")
    op.execute(
        "CREATE INDEX ix_persona_versions_embedding_hnsw "
        "ON persona_versions USING hnsw (embedding vector_cosine_ops) "
        "WHERE embedding IS NOT NULL"
    )
    op.create_index(
        "ix_persona_versions_org_persona",
        "persona_versions",
        ["organization_id", "persona_id", sa.text("version_number DESC")],
    )

    op.create_foreign_key(
        "fk_creator_personas_active_version",
        "creator_personas",
        "persona_versions",
        ["active_version_id"],
        ["id"],
        deferrable=True,
        initially="DEFERRED",
        ondelete="SET NULL",
    )

    # Mandatory ENABLE + FORCE ROW LEVEL SECURITY on all 4 new tenant/workspace tables
    for table in (
        "creator_profiles",
        "creator_onboarding_sessions",
        "creator_personas",
        "persona_versions",
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

        scope_expr = (
            f"({_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR} "
            f"AND ({_WS_ID_EXPR} IS NULL OR workspace_id = {_WS_ID_EXPR}))"
        )
        op.execute(
            f"CREATE POLICY {table}_select_policy ON {table} FOR SELECT USING ({scope_expr})"
        )
        op.execute(
            f"CREATE POLICY {table}_insert_policy ON {table} FOR INSERT WITH CHECK ({scope_expr})"
        )
        if table != "persona_versions":
            op.execute(
                f"CREATE POLICY {table}_update_policy ON {table} "
                f"FOR UPDATE USING ({scope_expr}) WITH CHECK ({scope_expr})"
            )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'contentos_app') THEN
                REVOKE UPDATE, DELETE ON TABLE persona_versions FROM contentos_app;
                REVOKE DELETE ON TABLE creator_profiles, creator_onboarding_sessions, creator_personas FROM contentos_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.drop_constraint("fk_creator_personas_active_version", "creator_personas", type_="foreignkey")

    for table in (
        "persona_versions",
        "creator_personas",
        "creator_onboarding_sessions",
        "creator_profiles",
    ):
        op.execute(f"DROP POLICY IF EXISTS {table}_select_policy ON {table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_insert_policy ON {table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_update_policy ON {table}")

    op.execute("DROP INDEX IF EXISTS ix_persona_versions_embedding_hnsw")
    op.drop_index("ix_persona_versions_org_persona", table_name="persona_versions")
    op.drop_table("persona_versions")
    op.drop_index("ix_creator_personas_org_ws", table_name="creator_personas")
    op.drop_table("creator_personas")
    op.drop_index("ix_onboarding_sessions_org_ws", table_name="creator_onboarding_sessions")
    op.drop_index("uq_onboarding_completion_idempotency", table_name="creator_onboarding_sessions")
    op.drop_table("creator_onboarding_sessions")
    op.drop_index("ix_creator_profiles_org_ws", table_name="creator_profiles")
    op.drop_index("uq_creator_profiles_active_workspace", table_name="creator_profiles")
    op.drop_table("creator_profiles")
