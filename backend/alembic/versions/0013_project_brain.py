"""project brain: brain_scans + code_symbols

Revision ID: 0013
Revises: 0012
Create Date: 2027-01-02

Phase 11b — the first half of 'repository understanding'. One scan
row per (repository, revision); many symbol rows per scan. A scan
is idempotent at the (repository_id, revision_id) level: re-scanning
the same revision returns the existing scan and does NOT duplicate
symbol rows.

code_symbols is a leaf-only table — no FK to hypotheses/proposals
yet. Those join paths appear when the investigator and repair
engines start using symbol context (Phase 11e+).
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ----- brain_scans ----------------------------------------------
    op.create_table(
        "brain_scans",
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
            "revision_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repo_revisions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # "running" → "ok" | "error" | "too_large" | "timeout"
        sa.Column("status", sa.String(32), nullable=False),
        # Sum of symbols persisted. Denormalised for cheap list views.
        sa.Column("symbol_count", sa.Integer, nullable=False, server_default=sa.text("0")),
        # One error message if status != "ok". Never includes file
        # contents — just the operational reason.
        sa.Column("error", sa.Text, nullable=True),
        # Languages the scan covered ("python" today; "typescript"
        # etc. once 11d lands). JSONB list.
        sa.Column(
            "languages",
            postgresql.JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "repository_id", "revision_id",
            name="uq_brain_scans_repo_revision",
        ),
    )
    op.create_index(
        "ix_brain_scans_tenant_created",
        "brain_scans",
        ["tenant_id", sa.text("created_at DESC")],
    )

    # ----- code_symbols ---------------------------------------------
    op.create_table(
        "code_symbols",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "scan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("brain_scans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Denormalised for fast cross-scan lookups without joining up.
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("language", sa.String(32), nullable=False),
        # "function" | "class" | "method" | "import"
        sa.Column("kind", sa.String(32), nullable=False),
        # Dotted name as the symbol would be referred to in source.
        # E.g. "app.auth.login.login" or "app.auth.login.LoginService".
        sa.Column("qualified_name", sa.String(512), nullable=False),
        # File path RELATIVE to the repo root. Always POSIX slashes.
        sa.Column("file_path", sa.String(1024), nullable=False),
        sa.Column("line_start", sa.Integer, nullable=False),
        sa.Column("line_end", sa.Integer, nullable=False),
        # First-line docstring, truncated to 300 chars. None if none.
        sa.Column("docstring_summary", sa.String(300), nullable=True),
    )
    op.create_index(
        "ix_code_symbols_scan", "code_symbols", ["scan_id"],
    )
    op.create_index(
        "ix_code_symbols_repo_qname",
        "code_symbols",
        ["repository_id", "qualified_name"],
    )


def downgrade() -> None:
    op.drop_index("ix_code_symbols_repo_qname", table_name="code_symbols")
    op.drop_index("ix_code_symbols_scan", table_name="code_symbols")
    op.drop_table("code_symbols")
    op.drop_index("ix_brain_scans_tenant_created", table_name="brain_scans")
    op.drop_table("brain_scans")
