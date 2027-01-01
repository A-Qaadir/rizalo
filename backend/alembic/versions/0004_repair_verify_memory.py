"""repair candidates, verification runs, memory entries

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-30

"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repair_candidates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "investigation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source", sa.String(32), nullable=False),  # ai | manual
        sa.Column("summary", sa.String(512), nullable=False),
        sa.Column("rationale", sa.Text, nullable=False),
        sa.Column("diff", sa.Text, nullable=False),
        sa.Column("status", sa.String(32), nullable=False),  # proposed | applied | rejected
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_repair_candidates_inv", "repair_candidates", ["investigation_id"]
    )

    op.create_table(
        "verification_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "repair_candidate_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repair_candidates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "test_run_before_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("test_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "test_run_after_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("test_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verdict", sa.String(32), nullable=False),  # fixed | not_fixed | regressed | error
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_verification_runs_repair",
        "verification_runs",
        ["repair_candidate_id"],
    )

    op.create_table(
        "memory_entries",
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
        sa.Column("kind", sa.String(32), nullable=False),  # repair_outcome | ...
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("payload", postgresql.JSONB, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_memory_tenant_repo_created",
        "memory_entries",
        ["tenant_id", "repository_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_memory_tenant_repo_created", table_name="memory_entries")
    op.drop_table("memory_entries")
    op.drop_index("ix_verification_runs_repair", table_name="verification_runs")
    op.drop_table("verification_runs")
    op.drop_index("ix_repair_candidates_inv", table_name="repair_candidates")
    op.drop_table("repair_candidates")
