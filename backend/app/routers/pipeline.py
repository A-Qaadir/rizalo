"""Phase 11e — test-run + auto-investigate router.

One endpoint:
  POST /repositories/{repo_id}/revisions/{sha}/test-runs
    Clones the revision, runs pytest in the sandbox, creates
    Investigations for each failing test. Returns the summary.

Rate-limited 2/min per tenant because each call can spend up to
15 minutes of sandbox CPU.
"""

from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.repository import RepoRevision, Repository
from app.pipeline.run_and_investigate import (
    PipelineError,
    run_and_investigate,
)
from app.ratelimit.deps import rate_limit
from app.schemas.pipeline import PipelineResultOut, RunTestsIn
from app.tenancy import Principal, get_principal

logger = logging.getLogger(__name__)
router = APIRouter(tags=["pipeline"])


def _get_repo_or_404(
    session: Session, repo_id: UUID, tenant_id: UUID,
) -> Repository:
    repo = session.get(Repository, repo_id)
    if repo is None or repo.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="repository not found")
    return repo


@router.post(
    "/repositories/{repo_id}/revisions/{sha}/test-runs",
    response_model=PipelineResultOut,
    dependencies=[Depends(rate_limit(limit=2, per_seconds=60))],
)
def start_test_run(
    repo_id: UUID,
    sha: str,
    payload: RunTestsIn,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> PipelineResultOut:
    repo = _get_repo_or_404(session, repo_id, principal.tenant_id)

    # Resolve or create RepoRevision for this sha.
    revision = session.execute(
        select(RepoRevision)
        .where(RepoRevision.repository_id == repo_id)
        .where(RepoRevision.commit_sha == sha)
    ).scalar_one_or_none()
    if revision is None:
        revision = RepoRevision(
            repository_id=repo_id,
            tenant_id=principal.tenant_id,
            commit_sha=sha,
            branch=repo.default_branch or "main",
        )
        session.add(revision)
        session.commit()
        session.refresh(revision)

    try:
        result = run_and_investigate(
            session,
            tenant_id=principal.tenant_id,
            repository=repo,
            revision=revision,
            test_path=payload.test_path,
            walltime_seconds=payload.walltime_seconds,
        )
    except PipelineError as exc:
        # Clone-layer failures or invalid test_path → 400, no TestRun row.
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return PipelineResultOut(
        test_run_id=result.test_run_id,
        status=result.status,
        total=result.total,
        passed=result.passed,
        failed=result.failed,
        errored=result.errored,
        skipped=result.skipped,
        investigation_ids=result.investigation_ids,
    )
