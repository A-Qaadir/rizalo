"""test_proposals: heuristic + AI-generated test candidates per investigation

Revision ID: 0011
Revises: 0010
Create Date: 2027-01-02

A TestProposal is a candidate test file the platform suggests adding
to a repository to either (a) reproduce the failure the investigation
pointed at more directly, or (b) act as a regression test after a
repair lands. Tenant-scoped like everything else; linked to an
investigation (1..N proposals per investigation, never the other
way).

status enum in practice: "proposed" | "accepted" | "rejected". Kept
as VARCHAR for easy future extension without a migration.
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "test_proposals",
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
        # "heuristic" today; "ai" when AITestGenerator lands in the
        # follow-up PR. Matches the Investigation.source convention.
        sa.Column("source", sa.String(32), nullable=False),
        # Human-readable one-liner; used in UI lists and PR bodies.
        sa.Column("summary", sa.String(512), nullable=False),
        # Why this test exists (what it guards against). One short
        # paragraph, NOT a stack trace dump.
        sa.Column("rationale", sa.Text, nullable=False),
        # The proposed filesystem path relative to the repo root,
        # e.g. "tests/test_feature_x.py".
        sa.Column("file_path", sa.String(512), nullable=False),
        # The candidate test function's name, e.g.
        # "test_deposit_rejects_negative_amount".
        sa.Column("test_name", sa.String(256), nullable=False),
        # Full test file body. No partial snippets — the reviewer sees
        # exactly what would land.
        sa.Column("code", sa.Text, nullable=False),
        # Which hypothesis ids this test is meant to cover. Empty list
        # is fine (heuristic may generate a "reproduce the failing
        # assertion" test without mapping to a specific hypothesis).
        sa.Column(
            "covers_hypothesis_ids",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "status",
            sa.String(32),
            nullable=False,
            server_default=sa.text("'proposed'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_test_proposals_investigation",
        "test_proposals",
        ["investigation_id"],
    )
    op.create_index(
        "ix_test_proposals_tenant_created",
        "test_proposals",
        ["tenant_id", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_test_proposals_tenant_created", table_name="test_proposals")
    op.drop_index("ix_test_proposals_investigation", table_name="test_proposals")
    op.drop_table("test_proposals")
