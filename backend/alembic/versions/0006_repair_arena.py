"""repair arena — multi-candidate comparison runs

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-30

"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "arena_runs",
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
        sa.Column(
            "investigation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "winner_repair_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repair_candidates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("winner_rationale", sa.Text, nullable=True),
        sa.Column("status", sa.String(32), nullable=False),  # completed|no_winner|error
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_arena_runs_investigation", "arena_runs", ["investigation_id"]
    )

    op.create_table(
        "arena_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "arena_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("arena_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repair_candidate_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repair_candidates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "verification_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("verification_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verdict", sa.String(32), nullable=False),
        sa.Column("risk_score", sa.Float, nullable=True),
        sa.Column("risk_band", sa.String(16), nullable=True),
        sa.Column("diff_size", sa.Integer, nullable=False),
        sa.Column("rank", sa.Integer, nullable=False),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("arena_run_id", "rank", name="uq_arena_entry_run_rank"),
    )
    op.create_index(
        "ix_arena_entries_run", "arena_entries", ["arena_run_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_arena_entries_run", table_name="arena_entries")
    op.drop_table("arena_entries")
    op.drop_index("ix_arena_runs_investigation", table_name="arena_runs")
    op.drop_table("arena_runs")
