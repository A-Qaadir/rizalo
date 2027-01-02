"""Phase 10a — TestProposal I/O schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class TestProposalOut(BaseModel):
    id: UUID
    investigation_id: UUID
    source: str
    summary: str
    rationale: str
    file_path: str
    test_name: str
    code: str
    covers_hypothesis_ids: list[str]
    status: str
    created_at: datetime


class TestProposalListOut(BaseModel):
    proposals: list[TestProposalOut]


class TestProposalCreateIn(BaseModel):
    """Optional — the POST endpoint currently runs the heuristic and
    needs no inputs, but this shape pre-reserves the field where the
    AI backend will take a `source` selector ("heuristic" / "ai") and
    an optional `note` from the requester."""

    source: str = Field(default="heuristic", pattern=r"^(heuristic|ai)$")
    note: str | None = Field(default=None, max_length=512)
