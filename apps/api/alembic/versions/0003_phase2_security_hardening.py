"""Phase 2 security closeout: tighten audit_logs insert RLS policy & revoke infra DML grants.

Revision ID: 0003_phase2_security_hardening
Revises: 0002_phase2_auth_multi_tenancy
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_phase2_security_hardening"
down_revision: str | None = "0002_phase2_auth_multi_tenancy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ORG_ID_EXPR = "NULLIF(current_setting('app.current_org_id', true), '')::uuid"
_USER_ID_EXPR = "NULLIF(current_setting('app.current_user_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("DROP POLICY IF EXISTS audit_logs_insert_policy ON audit_logs")
    op.execute(
        f"""
        CREATE POLICY audit_logs_insert_policy ON audit_logs
        FOR INSERT WITH CHECK (
            organization_id IS NULL
            OR ({_ORG_ID_EXPR} IS NOT NULL AND organization_id = {_ORG_ID_EXPR})
        )
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'contentos_app') THEN
                REVOKE INSERT, UPDATE, DELETE ON TABLE alembic_version FROM contentos_app;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'contentos_app') THEN
                GRANT INSERT, UPDATE, DELETE ON TABLE alembic_version TO contentos_app;
            END IF;
        END
        $$;
        """
    )
    op.execute("DROP POLICY IF EXISTS audit_logs_insert_policy ON audit_logs")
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
