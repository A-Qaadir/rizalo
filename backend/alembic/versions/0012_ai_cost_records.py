"""ai_cost_records: per-tenant AI provider spend

Revision ID: 0012
Revises: 0011
Create Date: 2027-01-02

Persists the CostRecord the AIAdapter already emits on every
successful completion (Phase 4 work; see app/ai/adapter.py::CostRecord).
Phase 10b shipped AI calls without this layer — fine while the
surface was exactly one tenant experimenting — but a multi-tenant
system needs a bounded spend contract before anyone accepts a
support call.

Shape mirrors CostRecord 1:1 plus tenant_id, feature (which subsystem
made the call), and created_at. `usd_cost` is nullable because the
provider doesn't always surface a dollar figure; the adapter never
guesses from token counts.
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_cost_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Which subsystem spent the money. One of: "test_generator",
        # "investigator", "repair_proposer" — kept as VARCHAR so new
        # features don't need a migration.
        sa.Column("feature", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("input_tokens", sa.Integer, nullable=False),
        sa.Column("output_tokens", sa.Integer, nullable=False),
        # Nullable — provider may not surface cost (the adapter NEVER
        # guesses from token counts, see app/ai/adapter.py).
        # (16, 6) = up to $9,999,999,999.999999 — absurdly more than any
        # realistic spend for one call, but avoids overflow pitfalls when
        # a test or an operator budget check sums multi-digit dollar
        # values (Phase 10c caught this via a test that recorded $1M).
        sa.Column("usd_cost", sa.Numeric(precision=16, scale=6), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    # The budget check queries "sum usd_cost for this tenant in the
    # last 24h"; this index keeps that cheap even as the table grows.
    op.create_index(
        "ix_ai_cost_records_tenant_time",
        "ai_cost_records",
        ["tenant_id", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_ai_cost_records_tenant_time", table_name="ai_cost_records")
    op.drop_table("ai_cost_records")
