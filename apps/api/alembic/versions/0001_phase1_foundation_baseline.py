"""Phase 1 foundation baseline: pgvector verification and foundation metadata table.

Revision ID: 0001_phase1_foundation
Revises:
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_phase1_foundation"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "foundation_schema_info",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("phase", sa.String(length=64), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "applied_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.execute(
        sa.text(
            "INSERT INTO foundation_schema_info (phase, description) "
            "VALUES ('phase-1-foundation', "
            "'Baseline infrastructure schema and pgvector verification')"
        )
    )


def downgrade() -> None:
    op.drop_table("foundation_schema_info")
