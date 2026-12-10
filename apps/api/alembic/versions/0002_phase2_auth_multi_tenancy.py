"""Phase 2 core authentication, multi-tenancy, split memberships, invitations, audit & RLS.

Revision ID: 0002_phase2_auth_multi_tenancy
Revises: 0001_phase1_foundation
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase2_auth_multi_tenancy"
down_revision: str | None = "0001_phase1_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORG_ID_EXPR = "NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_WS_ID_EXPR = "NULLIF(current_setting('app.current_workspace_id', true), '')::uuid"
_USER_ID_EXPR = "NULLIF(current_setting('app.current_user_id', true), '')::uuid"
_INVITE_HASH_EXPR = "NULLIF(current_setting('app.current_invite_token_hash', true), '')"


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_platform_admin", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "uq_users_email_active",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "user_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ip_masked", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_active_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index(
        "ix_user_sessions_active", "user_sessions", ["user_id", "revoked_at", "expires_at"]
    )
    op.create_index("ix_user_sessions_family_id", "user_sessions", ["token_family_id"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("generation", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_refresh_tokens_session_id", "refresh_tokens", ["session_id"])
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["token_family_id"])

    op.create_table(
        "email_verifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_email_verifications_user_id", "email_verifications", ["user_id"])

    op.create_table(
        "password_resets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_password_resets_user_id", "password_resets", ["user_id"])

    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False, unique=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("default_currency", sa.String(length=3), nullable=False, server_default="INR"),
        sa.Column("gstin", sa.String(length=20), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('active', 'suspended')", name="ck_organizations_status"),
    )

    op.create_table(
        "workspaces",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "slug", name="uq_workspaces_org_slug"),
        sa.UniqueConstraint("organization_id", "id", name="uq_workspaces_org_id"),
        sa.CheckConstraint("status IN ('active', 'archived')", name="ck_workspaces_status"),
    )
    op.create_index("ix_workspaces_org_id", "workspaces", ["organization_id"])

    op.create_table(
        "organization_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_memberships_org_user"),
        sa.CheckConstraint(
            "role IN ('org_owner', 'org_admin', 'finance_manager', 'member')",
            name="ck_org_memberships_role",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'revoked')", name="ck_org_memberships_status"
        ),
    )
    op.create_index("ix_org_memberships_user_id", "organization_memberships", ["user_id"])

    op.create_table(
        "workspace_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_ws_memberships_ws_user"),
        sa.ForeignKeyConstraint(
            ["organization_id", "workspace_id"],
            ["workspaces.organization_id", "workspaces.id"],
            name="fk_ws_memberships_org_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["organization_memberships.organization_id", "organization_memberships.user_id"],
            name="fk_ws_memberships_org_user",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "role IN ('creator', 'manager', 'viewer')", name="ck_ws_memberships_role"
        ),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'revoked')", name="ck_ws_memberships_status"
        ),
    )
    op.create_index("ix_ws_memberships_user_id", "workspace_memberships", ["user_id"])
    op.create_index(
        "ix_ws_memberships_org_ws", "workspace_memberships", ["organization_id", "workspace_id"]
    )

    op.create_table(
        "invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("organization_role", sa.String(length=32), nullable=False),
        sa.Column("workspace_assignments", postgresql.JSONB(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column(
            "invited_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "accepted_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "organization_role IN ('org_admin', 'finance_manager', 'member')",
            name="ck_invitations_org_role",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'revoked', 'expired')",
            name="ck_invitations_status",
        ),
    )
    op.create_index(
        "uq_invitations_pending_org_email",
        "invitations",
        ["organization_id", sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_invitations_email_status", "invitations", [sa.text("lower(email)"), "status"]
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=128), nullable=True),
        sa.Column("result", sa.String(length=32), nullable=False, server_default="success"),
        sa.Column(
            "metadata",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("correlation_id", sa.String(length=128), nullable=True),
        sa.Column("ip_masked", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_audit_logs_org_created",
        "audit_logs",
        ["organization_id", sa.text("created_at DESC")],
    )

    # Mandatory ENABLE + FORCE ROW LEVEL SECURITY on all tenant-owned tables
    tenant_tables = (
        "organizations",
        "workspaces",
        "organization_memberships",
        "workspace_memberships",
        "invitations",
        "audit_logs",
    )
    for table in tenant_tables:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # 1. organizations policies (non-recursive)
    op.execute(
        f"""
        CREATE POLICY organizations_select_policy ON organizations
        FOR SELECT USING (
            ({_ORG_ID_EXPR} IS NOT NULL AND id = {_ORG_ID_EXPR})
            OR (
                {_ORG_ID_EXPR} IS NULL
                AND {_USER_ID_EXPR} IS NOT NULL
                AND (
                    owner_user_id = {_USER_ID_EXPR}
                    OR EXISTS (
                        SELECT 1 FROM organization_memberships om
                        WHERE om.organization_id = organizations.id
                          AND om.user_id = {_USER_ID_EXPR}
                          AND om.status = 'active'
                    )
                )
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY organizations_insert_policy ON organizations
        FOR INSERT WITH CHECK (
            {_USER_ID_EXPR} IS NOT NULL
            AND owner_user_id = {_USER_ID_EXPR}
            AND ({_ORG_ID_EXPR} IS NULL OR id = {_ORG_ID_EXPR})
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY organizations_update_policy ON organizations
        FOR UPDATE USING (id = {_ORG_ID_EXPR})
        WITH CHECK (id = {_ORG_ID_EXPR})
        """
    )

    # 2. organization_memberships policies (non-recursive)
    op.execute(
        f"""
        CREATE POLICY org_memberships_select_policy ON organization_memberships
        FOR SELECT USING (
            ({_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR})
            OR ({_ORG_ID_EXPR} IS NULL AND {_USER_ID_EXPR} IS NOT NULL AND user_id = {_USER_ID_EXPR})
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY org_memberships_insert_policy ON organization_memberships
        FOR INSERT WITH CHECK (
            {_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR}
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY org_memberships_update_policy ON organization_memberships
        FOR UPDATE USING (organization_id = {_ORG_ID_EXPR})
        WITH CHECK (organization_id = {_ORG_ID_EXPR})
        """
    )
    op.execute(
        f"""
        CREATE POLICY org_memberships_delete_policy ON organization_memberships
        FOR DELETE USING (organization_id = {_ORG_ID_EXPR})
        """
    )

    # 3. workspaces policies
    op.execute(
        f"""
        CREATE POLICY workspaces_select_policy ON workspaces
        FOR SELECT USING (
            ({_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR})
            OR (
                {_ORG_ID_EXPR} IS NULL
                AND {_USER_ID_EXPR} IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM workspace_memberships wm
                    WHERE wm.workspace_id = workspaces.id
                      AND wm.user_id = {_USER_ID_EXPR}
                      AND wm.status = 'active'
                )
            )
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY workspaces_insert_policy ON workspaces
        FOR INSERT WITH CHECK (
            {_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR}
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY workspaces_update_policy ON workspaces
        FOR UPDATE USING (organization_id = {_ORG_ID_EXPR})
        WITH CHECK (organization_id = {_ORG_ID_EXPR})
        """
    )

    # 4. workspace_memberships policies
    op.execute(
        f"""
        CREATE POLICY ws_memberships_select_policy ON workspace_memberships
        FOR SELECT USING (
            (
                {_ORG_ID_EXPR} IS NOT NULL
                AND organization_id = {_ORG_ID_EXPR}
                AND ({_WS_ID_EXPR} IS NULL OR workspace_id = {_WS_ID_EXPR})
            )
            OR ({_ORG_ID_EXPR} IS NULL AND {_USER_ID_EXPR} IS NOT NULL AND user_id = {_USER_ID_EXPR})
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY ws_memberships_insert_policy ON workspace_memberships
        FOR INSERT WITH CHECK (
            {_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR}
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY ws_memberships_update_policy ON workspace_memberships
        FOR UPDATE USING (organization_id = {_ORG_ID_EXPR})
        WITH CHECK (organization_id = {_ORG_ID_EXPR})
        """
    )
    op.execute(
        f"""
        CREATE POLICY ws_memberships_delete_policy ON workspace_memberships
        FOR DELETE USING (organization_id = {_ORG_ID_EXPR})
        """
    )

    # 5. invitations policies
    op.execute(
        f"""
        CREATE POLICY invitations_select_policy ON invitations
        FOR SELECT USING (
            ({_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR})
            OR ({_INVITE_HASH_EXPR} IS NOT NULL AND token_hash = {_INVITE_HASH_EXPR})
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY invitations_insert_policy ON invitations
        FOR INSERT WITH CHECK (
            {_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR}
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY invitations_update_policy ON invitations
        FOR UPDATE USING (
            ({_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR})
            OR ({_INVITE_HASH_EXPR} IS NOT NULL AND token_hash = {_INVITE_HASH_EXPR})
        )
        WITH CHECK (
            ({_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR})
            OR ({_INVITE_HASH_EXPR} IS NOT NULL AND token_hash = {_INVITE_HASH_EXPR})
        )
        """
    )

    # 6. audit_logs policies (append-only: SELECT & INSERT only)
    op.execute(
        f"""
        CREATE POLICY audit_logs_select_policy ON audit_logs
        FOR SELECT USING (
            {_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR}
        )
        """
    )
    op.execute(
        f"""
        CREATE POLICY audit_logs_insert_policy ON audit_logs
        FOR INSERT WITH CHECK (
            organization_id IS NULL
            OR organization_id = {_ORG_ID_EXPR}
            OR ({_USER_ID_EXPR} IS NOT NULL AND actor_user_id = {_USER_ID_EXPR})
        )
        """
    )

    # Explicit privilege hardening for contentos_app (append-only audit_logs; no hard-delete on org/ws)
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'contentos_app') THEN
                REVOKE UPDATE, DELETE ON TABLE audit_logs FROM contentos_app;
                REVOKE DELETE ON TABLE organizations, workspaces, invitations FROM contentos_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    policies = [
        ("audit_logs", "audit_logs_select_policy"),
        ("audit_logs", "audit_logs_insert_policy"),
        ("invitations", "invitations_select_policy"),
        ("invitations", "invitations_insert_policy"),
        ("invitations", "invitations_update_policy"),
        ("workspace_memberships", "ws_memberships_select_policy"),
        ("workspace_memberships", "ws_memberships_insert_policy"),
        ("workspace_memberships", "ws_memberships_update_policy"),
        ("workspace_memberships", "ws_memberships_delete_policy"),
        ("workspaces", "workspaces_select_policy"),
        ("workspaces", "workspaces_insert_policy"),
        ("workspaces", "workspaces_update_policy"),
        ("organization_memberships", "org_memberships_select_policy"),
        ("organization_memberships", "org_memberships_insert_policy"),
        ("organization_memberships", "org_memberships_update_policy"),
        ("organization_memberships", "org_memberships_delete_policy"),
        ("organizations", "organizations_select_policy"),
        ("organizations", "organizations_insert_policy"),
        ("organizations", "organizations_update_policy"),
    ]
    for table, policy in policies:
        op.execute(f"DROP POLICY IF EXISTS {policy} ON {table}")

    op.drop_index("ix_audit_logs_org_created", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_invitations_email_status", table_name="invitations")
    op.drop_index("uq_invitations_pending_org_email", table_name="invitations")
    op.drop_table("invitations")
    op.drop_index("ix_ws_memberships_org_ws", table_name="workspace_memberships")
    op.drop_index("ix_ws_memberships_user_id", table_name="workspace_memberships")
    op.drop_table("workspace_memberships")
    op.drop_index("ix_org_memberships_user_id", table_name="organization_memberships")
    op.drop_table("organization_memberships")
    op.drop_index("ix_workspaces_org_id", table_name="workspaces")
    op.drop_table("workspaces")
    op.drop_table("organizations")
    op.drop_index("ix_password_resets_user_id", table_name="password_resets")
    op.drop_table("password_resets")
    op.drop_index("ix_email_verifications_user_id", table_name="email_verifications")
    op.drop_table("email_verifications")
    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_session_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index("ix_user_sessions_family_id", table_name="user_sessions")
    op.drop_index("ix_user_sessions_active", table_name="user_sessions")
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_index("uq_users_email_active", table_name="users")
    op.drop_table("users")
