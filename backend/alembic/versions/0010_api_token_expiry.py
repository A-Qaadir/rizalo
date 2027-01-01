"""api_tokens: optional expiry

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-31

Adds a nullable `expires_at` column so a minted token can carry a
deadline. NULL preserves the pre-0010 behaviour for tokens minted
before this migration (no expiry), so this is a transparent upgrade
for existing deployments.
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "api_tokens",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    # A partial index on non-NULL expires_at keeps "which tokens expire
    # soon" cheap without indexing the long tail of never-expiring ones.
    op.create_index(
        "ix_api_tokens_expires_at",
        "api_tokens",
        ["expires_at"],
        postgresql_where=sa.text("expires_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_api_tokens_expires_at", table_name="api_tokens")
    op.drop_column("api_tokens", "expires_at")
