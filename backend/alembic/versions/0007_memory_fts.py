"""memory_entries FTS: generated tsvector + GIN index

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-30

CLAUDE.md §6: "Engineering Memory retrieval (pgvector when measured
useful)." We measure lexical FTS first. pgvector gets its own ADR and
its own migration only once a benchmark run justifies the complexity.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


_GENERATED_SQL = """
ALTER TABLE memory_entries
  ADD COLUMN search_vec tsvector
    GENERATED ALWAYS AS (
      setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
      setweight(to_tsvector('english', coalesce(body, '')), 'B') ||
      setweight(to_tsvector('english', coalesce(payload::text, '')), 'C')
    ) STORED
"""


def upgrade() -> None:
    op.execute(_GENERATED_SQL)
    op.create_index(
        "ix_memory_search_vec",
        "memory_entries",
        ["search_vec"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_memory_search_vec", table_name="memory_entries")
    op.drop_column("memory_entries", "search_vec")
