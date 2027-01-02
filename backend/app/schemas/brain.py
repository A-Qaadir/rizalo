"""Project Brain HTTP schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class BrainScanOut(BaseModel):
    id: UUID
    repository_id: UUID
    revision_id: UUID
    status: str
    symbol_count: int
    error: str | None
    languages: list[str]
    created_at: datetime
    finished_at: datetime | None


class CodeSymbolOut(BaseModel):
    id: UUID
    scan_id: UUID
    language: str
    kind: str
    qualified_name: str
    file_path: str
    line_start: int
    line_end: int
    docstring_summary: str | None


class CodeSymbolListOut(BaseModel):
    symbols: list[CodeSymbolOut]
    scan: BrainScanOut | None


class BrainScanSummaryOut(BaseModel):
    """Compact view for the project-detail 'Brain' card: counts
    grouped by kind + top-5 files by symbol density."""

    scan: BrainScanOut
    counts_by_kind: dict[str, int]
