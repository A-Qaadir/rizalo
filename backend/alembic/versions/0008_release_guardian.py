"""release_decisions \u2014 guardian block/warn/pass gate

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-30

"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "release_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("release_ref", sa.String(255), nullable=False),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column(
            "arena_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("arena_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decision", sa.String(16), nullable=False),  # block | warn | pass
        sa.Column("risk_score", sa.Float, nullable=True),
        sa.Column("risk_band", sa.String(16), nullable=True),
        sa.Column("rationale", sa.Text, nullable=False),
        sa.Column("evidence", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_release_decisions_repo_commit",
        "release_decisions",
        ["repository_id", "commit_sha"],
    )


def downgrade() -> None:
    op.drop_index("ix_release_decisions_repo_commit", table_name="release_decisions")
    op.drop_table("release_decisions")
