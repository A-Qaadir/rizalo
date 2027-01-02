"""Phase 11e — the clone-run-investigate pipeline.

Closes the golden-rule loop end-to-end:
    register repo → pick a commit sha → run the repo's test suite
    in the sandbox → for each failing test, create an Investigation
    with ranked hypotheses → surfaces in the UI → Generate test
    proposals as before.

Idempotency-ish: we create a fresh TestRun row per call (no
deduplication), because running tests twice at the same commit can
meaningfully yield different results (flaky tests, clock-dependent
logic). Investigations are created from whatever failures this run
produced. Prior runs and their investigations stay in the DB.

The sandbox runner image is built on first use by
`DockerSandbox.ensure_runner_image`. No public pulls at call time.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.brain.clone import (
    CloneError,
    cloned_workspace,
)
from app.config import get_settings
from app.models.repository import RepoRevision, Repository
from app.models.testing import Hypothesis, Investigation, TestResult, TestRun
from app.sandbox import DockerSandbox
from app.testing.investigate import HeuristicRanker
from app.testing.runner import InvalidTestPath, TestRunService

logger = logging.getLogger(__name__)


class PipelineError(RuntimeError):
    """User-surfaceable pipeline failure. Safe to echo to the caller."""


@dataclass(frozen=True)
class PipelineResult:
    test_run_id: UUID
    status: str  # "ok" | "failed" | "error"
    total: int
    passed: int
    failed: int
    errored: int
    skipped: int
    investigation_ids: list[UUID]


def run_and_investigate(
    session: Session,
    *,
    tenant_id: UUID,
    repository: Repository,
    revision: RepoRevision,
    test_path: str = "tests",
    walltime_seconds: int = 180,
) -> PipelineResult:
    """End-to-end: clone → pytest → investigations.

    Never raises from inside the pipeline itself; caller-visible
    errors become a TestRun row with status="error" so the UI can
    show a real record instead of a crash.

    The clone layer DOES raise CloneError subclasses (URLRejected
    etc.) — those are surfaced as PipelineError because there's
    nothing to persist against yet (no TestRun row created).
    """
    settings = get_settings()
    parent = Path(settings.repo_storage_dir).expanduser().resolve()

    try:
        with cloned_workspace(
            url=repository.url,
            branch=revision.branch,
            commit_sha=revision.commit_sha,
            parent_dir=parent,
        ) as ws:
            sandbox = DockerSandbox()
            runner = TestRunService(session, sandbox)
            try:
                test_run_id = runner.run_pytest(
                    repository=repository,
                    revision=revision,
                    workspace_path=ws.path,
                    test_path=test_path,
                    walltime_seconds=walltime_seconds,
                )
            except InvalidTestPath as exc:
                raise PipelineError(str(exc)) from exc

            test_run = session.get(TestRun, test_run_id)
            if test_run is None:
                raise PipelineError("test run vanished after creation")

            # Create Investigation + Hypotheses per failing test result.
            investigation_ids = _investigate_failures(
                session,
                tenant_id=tenant_id,
                test_run=test_run,
                workspace=ws.path,
            )

            return PipelineResult(
                test_run_id=test_run.id,
                status=test_run.status,
                total=test_run.total,
                passed=test_run.passed,
                failed=test_run.failed,
                errored=test_run.errored,
                skipped=test_run.skipped,
                investigation_ids=investigation_ids,
            )
    except CloneError as exc:
        # No TestRun row was created — surface so the router returns 400.
        raise PipelineError(str(exc)) from exc


def _investigate_failures(
    session: Session,
    *,
    tenant_id: UUID,
    test_run: TestRun,
    workspace: Path,
) -> list[UUID]:
    """For each failing TestResult in this run, create an Investigation
    + ranked hypotheses (heuristic only — AI path is a follow-up when
    per-tenant BYOK is consulted).

    Returns the list of investigation ids created. Idempotent at the
    test_result level: if an investigation already exists for this
    test_result (from a prior run / retry), it's NOT re-created.
    """
    failing: list[TestResult] = [
        r for r in test_run.results
        if r.outcome in ("failed", "error")
    ]

    ranker = HeuristicRanker()
    created: list[UUID] = []

    for tr in failing:
        # Skip if an investigation already exists for this test_result.
        existing = session.query(Investigation).filter(
            Investigation.test_result_id == tr.id,
        ).first()
        if existing is not None:
            created.append(existing.id)
            continue

        ranked = ranker.investigate(tr, workspace)
        inv = Investigation(
            tenant_id=tenant_id,
            test_run_id=test_run.id,
            test_result_id=tr.id,
            status="ok",
            source="heuristic",
        )
        session.add(inv)
        session.flush()  # need inv.id for hypothesis rows

        for rh in ranked:
            session.add(Hypothesis(
                tenant_id=tenant_id,
                investigation_id=inv.id,
                rank=rh.rank,
                summary=rh.summary,
                rationale=rh.rationale,
                confidence=rh.confidence,
                evidence=[e.as_dict() for e in rh.evidence],
            ))

        created.append(inv.id)

    session.commit()
    logger.info(
        "pipeline_investigations_created",
        extra={
            "test_run_id": str(test_run.id),
            "failing_count": len(failing),
            "created_count": len(created),
        },
    )
    return created
