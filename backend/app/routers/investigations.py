"""Investigation routes (Phase 11c).

Two endpoints:
  GET /repositories/{repo_id}/investigations
      List investigations for a repo, newest first. Compact shape —
      failing test + top hypothesis summary only.
  GET /investigations/{id}
      Full detail — all hypotheses ranked, evidence included.

Both enforce the standard cross-tenant 404 convention. Investigations
are created by the testing pipeline (app/testing/investigate.py) as a
side-effect of test runs; this router is strictly read-only.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.db import get_session
from app.models.repository import Repository
from app.models.testing import Investigation, TestResult
from app.schemas.investigation import (
    FailingTestOut,
    HypothesisOut,
    InvestigationDetailOut,
    InvestigationListItemOut,
    InvestigationListOut,
)
from app.tenancy import Principal, get_principal

router = APIRouter(tags=["investigations"])


def _failing_test_out(tr: TestResult) -> FailingTestOut:
    return FailingTestOut(
        id=tr.id,
        classname=tr.classname,
        name=tr.name,
        file=tr.file,
        line=tr.line,
        outcome=tr.outcome,
        message=tr.message,
        duration_seconds=tr.duration_seconds,
    )


@router.get(
    "/repositories/{repo_id}/investigations",
    response_model=InvestigationListOut,
)
def list_investigations(
    repo_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> InvestigationListOut:
    repo = session.get(Repository, repo_id)
    if repo is None or repo.tenant_id != principal.tenant_id:
        # 404 (never 403) — cross-tenant leak protection, same
        # convention as every other tenanted surface.
        raise HTTPException(status_code=404, detail="repository not found")

    from app.models.testing import TestRun
    rows = list(
        session.execute(
            select(Investigation)
            .options(selectinload(Investigation.hypotheses))
            .join(TestRun, Investigation.test_run_id == TestRun.id)
            .where(TestRun.repository_id == repo_id)
            .where(Investigation.tenant_id == principal.tenant_id)
            .order_by(desc(Investigation.created_at))
        ).scalars()
    )

    # Eager-load the TestResult rows in one go to keep this O(1) queries
    # even for lists of 100 investigations.
    tr_ids = {inv.test_result_id for inv in rows}
    test_results: dict[UUID, TestResult] = {}
    if tr_ids:
        for tr in session.execute(
            select(TestResult).where(TestResult.id.in_(tr_ids))
        ).scalars():
            test_results[tr.id] = tr

    out: list[InvestigationListItemOut] = []
    for inv in rows:
        tr = test_results.get(inv.test_result_id)
        if tr is None:
            continue  # orphaned — skip, never happens via FK but be safe
        top = inv.hypotheses[0] if inv.hypotheses else None
        out.append(
            InvestigationListItemOut(
                id=inv.id,
                status=inv.status,
                source=inv.source,
                created_at=inv.created_at,
                failing_test=_failing_test_out(tr),
                top_hypothesis_summary=(top.summary if top else None),
            )
        )
    return InvestigationListOut(investigations=out)


@router.get(
    "/investigations/{investigation_id}",
    response_model=InvestigationDetailOut,
)
def get_investigation(
    investigation_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> InvestigationDetailOut:
    inv = session.execute(
        select(Investigation)
        .options(selectinload(Investigation.hypotheses))
        .where(Investigation.id == investigation_id)
    ).scalar_one_or_none()
    if inv is None or inv.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="investigation not found")

    tr = session.get(TestResult, inv.test_result_id)
    if tr is None:
        raise HTTPException(
            status_code=500,
            detail="investigation references a missing test result",
        )

    return InvestigationDetailOut(
        id=inv.id,
        status=inv.status,
        source=inv.source,
        created_at=inv.created_at,
        failing_test=_failing_test_out(tr),
        hypotheses=[
            HypothesisOut(
                id=h.id,
                rank=h.rank,
                summary=h.summary,
                rationale=h.rationale,
                confidence=h.confidence,
                evidence=h.evidence or [],
            )
            for h in inv.hypotheses
        ],
    )
