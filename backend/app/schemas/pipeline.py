"""Pipeline HTTP schemas (Phase 11e)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class RunTestsIn(BaseModel):
    """Optional test_path; defaults to the repo's `tests/` dir.

    Pattern deliberately narrow — the runner re-validates to prevent
    any shell metacharacter injection even if a bad pattern sneaks
    past us.
    """

    test_path: str = Field(
        default="tests",
        min_length=1,
        max_length=512,
        pattern=r"^[A-Za-z0-9_./*-]+$",
    )
    walltime_seconds: int = Field(default=180, ge=10, le=900)


class PipelineResultOut(BaseModel):
    test_run_id: UUID
    status: str
    total: int
    passed: int
    failed: int
    errored: int
    skipped: int
    investigation_ids: list[UUID]
