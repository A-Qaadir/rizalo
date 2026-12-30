"""Pydantic schemas for the Release Guardian endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class GuardianDecisionIn(BaseModel):
    release_ref: str = Field(..., min_length=1, max_length=255)
    commit_sha: str = Field(..., min_length=7, max_length=64)
    arena_run_id: UUID

    @field_validator("commit_sha")
    @classmethod
    def _check_sha(cls, v: str) -> str:
        if not all(c in "0123456789abcdefABCDEF" for c in v):
            raise ValueError("commit_sha must be hexadecimal")
        return v.lower()


class GuardianDecisionOut(BaseModel):
    id: UUID
    release_ref: str
    commit_sha: str
    arena_run_id: UUID | None
    decision: str  # block | warn | pass
    risk_score: float | None
    risk_band: str | None
    rationale: str
    evidence: dict
    created_at: datetime


class GuardianDecisionListOut(BaseModel):
    decisions: list[GuardianDecisionOut]
