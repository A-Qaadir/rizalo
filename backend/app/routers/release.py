"""Release Guardian routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.repair import ArenaRun, ReleaseDecision
from app.models.repository import Repository
from app.release.guardian import ReleaseGuardian
from app.schemas.release import (
    GuardianDecisionIn,
    GuardianDecisionListOut,
    GuardianDecisionOut,
)
from app.ratelimit.deps import rate_limit
from app.tenancy import Principal, get_principal

router = APIRouter(tags=["release"])


def _to_out(row: ReleaseDecision) -> GuardianDecisionOut:
    return GuardianDecisionOut(
        id=row.id,
        release_ref=row.release_ref,
        commit_sha=row.commit_sha,
        arena_run_id=row.arena_run_id,
        decision=row.decision,
        risk_score=row.risk_score,
        risk_band=row.risk_band,
        rationale=row.rationale,
        evidence=row.evidence,
        created_at=row.created_at,
    )


@router.post(
    "/repositories/{repository_id}/release-decisions",
    response_model=GuardianDecisionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(limit=60, per_seconds=60))],
)
def create_release_decision(
    repository_id: UUID,
    payload: GuardianDecisionIn,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> GuardianDecisionOut:
    repo = session.get(Repository, repository_id)
    if repo is None or repo.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="repository not found")

    arena = session.get(ArenaRun, payload.arena_run_id)
    if arena is None or arena.tenant_id != principal.tenant_id or arena.repository_id != repo.id:
        raise HTTPException(status_code=404, detail="arena run not found")

    outcome = ReleaseGuardian(session).decide(
        repository=repo,
        release_ref=payload.release_ref,
        commit_sha=payload.commit_sha,
        arena=arena,
    )
    row = session.get(ReleaseDecision, outcome.decision_id)
    return _to_out(row)


@router.get(
    "/repositories/{repository_id}/release-decisions",
    response_model=GuardianDecisionListOut,
)
def list_release_decisions(
    repository_id: UUID,
    limit: int = Query(default=25, ge=1, le=100),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> GuardianDecisionListOut:
    repo = session.get(Repository, repository_id)
    if repo is None or repo.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="repository not found")

    rows = session.execute(
        select(ReleaseDecision)
        .where(
            ReleaseDecision.tenant_id == principal.tenant_id,
            ReleaseDecision.repository_id == repo.id,
        )
        .order_by(desc(ReleaseDecision.created_at))
        .limit(limit)
    ).scalars().all()
    return GuardianDecisionListOut(decisions=[_to_out(r) for r in rows])
