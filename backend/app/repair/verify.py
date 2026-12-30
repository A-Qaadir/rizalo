"""Independent verification.

A verifier re-runs the test suite on a mutable copy of the workspace
after a patch is applied, using a SEPARATE sandbox instance from the
one that ran the original tests. The separation is required by
CLAUDE.md §4 / Definition of Done: "independent verification" means the
verifier's result must not be influenced by anything the repair pool did.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy.orm import Session

from app.models.repair import RepairCandidate, VerificationRun
from app.models.repository import RepoRevision, Repository
from app.models.testing import TestRun
from app.repair.workspace import PatchError, apply_unified_diff, copy_workspace
from app.sandbox import DockerSandbox
from app.testing.runner import TestRunService

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class VerificationOutcome:
    verdict: str  # fixed | not_fixed | regressed | error
    notes: str
    before_run_id: UUID | None
    after_run_id: UUID | None


class IndependentVerifier:
    """Runs the test suite BEFORE and AFTER a patch, using a sandbox
    instance distinct from the one the caller used for the original run."""

    def __init__(
        self,
        session: Session,
        verifier_sandbox: DockerSandbox,
    ) -> None:
        self._session = session
        # Explicit: this is the verifier's sandbox, not the proposer's.
        self._sandbox = verifier_sandbox

    def verify(
        self,
        *,
        repository: Repository,
        revision: RepoRevision,
        source_workspace: Path,
        repair: RepairCandidate,
        test_path: str = "tests",
        walltime_seconds: int = 60,
    ) -> VerificationOutcome:
        runner = TestRunService(self._session, self._sandbox)

        # BEFORE: baseline run on a clean copy, to be sure what "before"
        # really was (the caller's earlier run could have been months ago).
        before_ws = copy_workspace(source_workspace)
        try:
            before_run_id = runner.run_pytest(
                repository=repository,
                revision=revision,
                workspace_path=before_ws,
                test_path=test_path,
                walltime_seconds=walltime_seconds,
            )
        finally:
            shutil.rmtree(before_ws.parent, ignore_errors=True)
        before_run = self._session.get(TestRun, before_run_id)
        assert before_run is not None

        # APPLY: patch a fresh copy, then run the suite there.
        after_ws = copy_workspace(source_workspace)
        try:
            try:
                apply_unified_diff(after_ws, repair.diff)
            except PatchError as exc:
                return self._record(
                    repair,
                    verdict="error",
                    notes=f"patch did not apply: {exc}",
                    before=before_run_id,
                    after=None,
                )
            after_run_id = runner.run_pytest(
                repository=repository,
                revision=revision,
                workspace_path=after_ws,
                test_path=test_path,
                walltime_seconds=walltime_seconds,
            )
        finally:
            shutil.rmtree(after_ws.parent, ignore_errors=True)
        after_run = self._session.get(TestRun, after_run_id)
        assert after_run is not None

        verdict, notes = _compare(before_run, after_run)
        return self._record(
            repair,
            verdict=verdict,
            notes=notes,
            before=before_run_id,
            after=after_run_id,
        )

    def _record(
        self,
        repair: RepairCandidate,
        *,
        verdict: str,
        notes: str,
        before: UUID | None,
        after: UUID | None,
    ) -> VerificationOutcome:
        vr = VerificationRun(
            tenant_id=repair.tenant_id,
            repair_candidate_id=repair.id,
            test_run_before_id=before,
            test_run_after_id=after,
            verdict=verdict,
            notes=notes,
        )
        self._session.add(vr)
        self._session.commit()
        logger.info(
            "verification_recorded",
            repair_id=str(repair.id),
            verdict=verdict,
            before=str(before) if before else None,
            after=str(after) if after else None,
        )
        return VerificationOutcome(
            verdict=verdict,
            notes=notes,
            before_run_id=before,
            after_run_id=after,
        )


def _compare(before: TestRun, after: TestRun) -> tuple[str, str]:
    """Verdict rules, deliberately conservative."""
    if after.status == "error":
        return "error", "verification run errored or was killed by the sandbox"
    before_failed = before.failed + before.errored
    after_failed = after.failed + after.errored
    if after_failed == 0 and before_failed > 0:
        return (
            "fixed",
            f"all tests pass after patch (was {before.failed} failed, "
            f"{before.errored} errored; now 0/0 over {after.total} tests)",
        )
    if after_failed >= before_failed and after.passed < before.passed:
        return (
            "regressed",
            f"patch introduced regressions: {after_failed} failing after "
            f"(was {before_failed}); {before.passed} -> {after.passed} passing",
        )
    if after_failed > 0:
        return (
            "not_fixed",
            f"some tests still fail after patch: {after_failed} failing "
            f"(was {before_failed})",
        )
    return (
        "fixed",
        f"all tests pass after patch ({after.total} total)",
    )
