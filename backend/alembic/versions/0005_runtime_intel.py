"""runtime ingest keys + runtime spans

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-30

"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "runtime_ingest_keys",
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
        sa.Column("label", sa.String(128), nullable=False),
        # SHA-256 of the raw key. The raw key is only ever shown ONCE at
        # creation time — stored hash means a DB dump cannot be replayed
        # as live credentials.
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("key_prefix", sa.String(16), nullable=False),  # first 8 chars for display
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_runtime_keys_tenant_repo",
        "runtime_ingest_keys",
        ["tenant_id", "repository_id"],
    )

    op.create_table(
        "runtime_spans",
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
        # OTel identifiers (stored as hex strings — cheap to index, cheap
        # to correlate from test output that prints them).
        sa.Column("trace_id", sa.String(32), nullable=False, index=True),
        sa.Column("span_id", sa.String(16), nullable=False),
        sa.Column("parent_span_id", sa.String(16), nullable=True),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),  # SPAN_KIND_*
        sa.Column("status_code", sa.String(16), nullable=False),  # OK|ERROR|UNSET
        sa.Column("status_message", sa.Text, nullable=True),
        sa.Column("start_unix_nano", sa.BigInteger, nullable=False),
        sa.Column("end_unix_nano", sa.BigInteger, nullable=False),
        sa.Column("service_name", sa.String(256), nullable=True, index=True),
        sa.Column("resource", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("attributes", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("events", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_runtime_spans_tenant_repo_received",
        "runtime_spans",
        ["tenant_id", "repository_id", "received_at"],
    )
    op.create_index(
        "ix_runtime_spans_span_id",
        "runtime_spans",
        ["span_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_runtime_spans_span_id", table_name="runtime_spans")
    op.drop_index(
        "ix_runtime_spans_tenant_repo_received", table_name="runtime_spans"
    )
    op.drop_table("runtime_spans")
    op.drop_index(
        "ix_runtime_keys_tenant_repo", table_name="runtime_ingest_keys"
    )
    op.drop_table("runtime_ingest_keys")
