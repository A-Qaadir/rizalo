"""Investigation I/O schemas (Phase 11c)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class FailingTestOut(BaseModel):
    """Minimal view of the TestResult this investigation points at."""

    id: UUID
    classname: str
    name: str
    file: str | None
    line: int | None
    outcome: str
    message: str | None
    duration_seconds: float


class HypothesisOut(BaseModel):
    id: UUID
    rank: int
    summary: str
    rationale: str
    confidence: float
    evidence: list[dict]


class InvestigationListItemOut(BaseModel):
    """Compact row used in list views — no full rationales, no tracebacks."""

    id: UUID
    status: str
    source: str
    created_at: datetime
    failing_test: FailingTestOut
    top_hypothesis_summary: str | None


class InvestigationListOut(BaseModel):
    investigations: list[InvestigationListItemOut]


class InvestigationDetailOut(BaseModel):
    """Full detail for the single-investigation page."""

    id: UUID
    status: str
    source: str
    created_at: datetime
    failing_test: FailingTestOut
    hypotheses: list[HypothesisOut]
