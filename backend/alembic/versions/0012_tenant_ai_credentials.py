"""tenant_ai_credentials + tenant_ai_budget + ai_cost_records

Revision ID: 0012
Revises: 0011
Create Date: 2027-01-02

Three tables in one migration because they're a single feature
(BYOK + per-tenant budget + cost ledger) that should never be
half-applied on a deployment. The 10d contract is atomic.

tenant_ai_credentials: tenant's own Anthropic API key, Fernet-
  encrypted. One row per (tenant_id, provider). `key_ciphertext`
  is the only place the key ever lives; `key_fingerprint` is a
  display-safe "sk-a…xyz9" the UI shows instead of the key.

tenant_ai_budget: per-tenant daily $ ceiling. One row per tenant,
  populated on first access with the platform default. Operators
  raise/lower per tenant up to ai_max_daily_usd_budget.

ai_cost_records: one row per successful AI call. Same shape as the
  closed PR #37 proposed, kept here so BYOK + budget + ledger land
  atomically (no half-migrated state where a tenant can supply a
  key but the cost isn't being accounted for).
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
    # ----- tenant_ai_credentials ------------------------------------
    op.create_table(
        "tenant_ai_credentials",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # "anthropic" today; kept as VARCHAR so a future provider
        # doesn't need a migration.
        sa.Column("provider", sa.String(32), nullable=False),
        # Fernet ciphertext of the plaintext API key. Never stored in
        # plaintext anywhere. NEVER logged. The only reader is
        # app/ai/vault.py::Vault.decrypt().
        sa.Column("key_ciphertext", sa.Text, nullable=False),
        # Display-safe identifier (`sk-a…xyz9`). Safe to show in the
        # UI; reveals nothing beyond what the user who pasted the key
        # already saw.
        sa.Column("key_fingerprint", sa.String(64), nullable=False),
        # Operator-supplied label ("Production", "Personal", "CI")
        # so a tenant with multiple environments can tell them apart.
        sa.Column("label", sa.String(128), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "tenant_id", "provider",
            name="uq_tenant_ai_credentials_tenant_provider",
        ),
    )

    # ----- tenant_ai_budget -----------------------------------------
    op.create_table(
        "tenant_ai_budget",
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            primary_key=True,  # one row per tenant
        ),
        # Per-tenant daily $ ceiling. Enforced in app/ai/budget.py;
        # value is clamped to [0, settings.ai_max_daily_usd_budget]
        # at write time so a compromised session can't set it to 1M.
        sa.Column(
            "daily_usd",
            sa.Numeric(precision=10, scale=2),
            nullable=False,
            server_default=sa.text("5.00"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # ----- ai_cost_records ------------------------------------------
    op.create_table(
        "ai_cost_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Which subsystem spent the money. One of "test_generator",
        # "investigator", "repair_proposer"; VARCHAR so a new feature
        # doesn't need a migration.
        sa.Column("feature", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("input_tokens", sa.Integer, nullable=False),
        sa.Column("output_tokens", sa.Integer, nullable=False),
        # NULLable on purpose. Provider doesn't always surface a $
        # figure; we NEVER guess from token counts. A NULL row does
        # not count toward a tenant's budget (app/ai/budget.py).
        sa.Column("usd_cost", sa.Numeric(precision=16, scale=6), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_ai_cost_records_tenant_time",
        "ai_cost_records",
        ["tenant_id", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_ai_cost_records_tenant_time", table_name="ai_cost_records")
    op.drop_table("ai_cost_records")
    op.drop_table("tenant_ai_budget")
    op.drop_table("tenant_ai_credentials")
