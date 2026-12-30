"""Pydantic schemas for memory retrieval endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class MemoryEntryOut(BaseModel):
    id: UUID
    kind: str
    title: str
    body: str
    payload: dict
    created_at: datetime
    rank: float = Field(..., description="ts_rank_cd for text queries; 0 otherwise")


class MemorySearchOut(BaseModel):
    query: str | None
    kind: str | None
    verdict: str | None
    hits: list[MemoryEntryOut]
