"""Project Brain ORM (Phase 11b).

BrainScan is one row per (repository, revision). CodeSymbol is many
rows per scan, each describing one symbol the extractor found.

Neither model carries a relationship back to Investigation or
TestProposal yet — that join appears when the investigator starts
reading symbol context (later in Phase 11).
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class BrainScan(Base):
    __tablename__ = "brain_scans"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    repository_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("repositories.id"), nullable=False)
    revision_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("repo_revisions.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    symbol_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    languages: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CodeSymbol(Base):
    __tablename__ = "code_symbols"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False)
    scan_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("brain_scans.id"), nullable=False)
    repository_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("repositories.id"), nullable=False)
    language: Mapped[str] = mapped_column(String(32), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    qualified_name: Mapped[str] = mapped_column(String(512), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    line_start: Mapped[int] = mapped_column(Integer, nullable=False)
    line_end: Mapped[int] = mapped_column(Integer, nullable=False)
    docstring_summary: Mapped[str | None] = mapped_column(String(300), nullable=True)
