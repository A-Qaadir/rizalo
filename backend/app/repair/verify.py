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
from app.testing.impact import build_import_graph, select_tests
from app.testing.paths import is_test_path as _is_test_path  # re-export
from app.testing.runner import TestRunService

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class VerificationOutcome:
    verdict: str  # fixed | not_fixed | regressed | error
    notes: str
    before_run_id: UUID | None
    after_run_id: UUID | None
    verification_run_id: UUID | None = None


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
                applied = apply_unified_diff(after_ws, repair.diff)
            except PatchError as exc:
                return self._record(
                    repair,
                    verdict="error",
                    notes=f"patch did not apply: {exc}",
                    before=before_run_id,
                    after=None,
                )

            # Golden rule: the test, not the patch, is the oracle. Refuse
            # any patch that touches a test file — otherwise a weakened
            # assertion would re-run green and we'd write "fixed" to memory.
            tainted = [f for f in applied.files_changed if _is_test_path(f)]
            if tainted:
                return self._record(
                    repair,
                    verdict="error",
                    notes=(
                        f"patch modified test file(s) {tainted}; refusing to "
                        "verify because a weakened test would bias the oracle"
                    ),
                    before=before_run_id,
                    after=None,
                )

            # Change-impact: run only the tests whose transitive
            # imports touch a changed file. If the selector hits a
            # non-python change, a dynamic import, or something it
            # can't reason about, it returns a fallback reason and we
            # run the whole suite — safety over speed.
            selected_paths: str | list[str] = test_path
            selection_note = "ran full suite (no change-impact selection)"
            try:
                # Build BOTH graphs — the before-patch one catches tests
                # whose reverse-import edge was only there BEFORE (e.g. a
                # file the patch deleted). Without this a removed
                # re-export would make the verifier miss the broken test
                # and record a false ``fixed``.
                before_graph = build_import_graph(source_workspace)
                after_graph = build_import_graph(after_ws)
                selected, fallback = select_tests(
                    [before_graph, after_graph], list(applied.files_changed)
                )
                if fallback is None and selected:
                    selected_paths = selected
                    selection_note = (
                        f"change-impact selected {len(selected)} test file(s) "
                        f"from {len(applied.files_changed)} changed file(s)"
                    )
                elif fallback is not None:
                    selection_note = f"full suite (fallback: {fallback})"
            except Exception as exc:  # noqa: BLE001 — safety net
                logger.warning("change_impact_failed", error=str(exc))
                selection_note = f"full suite (change-impact errored: {exc})"

            after_run_id = runner.run_pytest(
                repository=repository,
                revision=revision,
                workspace_path=after_ws,
                test_path=selected_paths,
                walltime_seconds=walltime_seconds,
            )
        finally:
            shutil.rmtree(after_ws.parent, ignore_errors=True)
        after_run = self._session.get(TestRun, after_run_id)
        assert after_run is not None

        verdict, notes = _compare(before_run, after_run)
        notes = f"{notes}\n{selection_note}"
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
        self._session.refresh(vr)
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
            verification_run_id=vr.id,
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
    # Only flag a true regression: failures must actually exist AFTER the
    # patch AND the passing count must drop. A pass -> skip transition is
    # NOT a regression (the test still didn't fail), so require the "after"
    # run to have real failures before we blame the patch.
    if after_failed > 0 and after_failed >= before_failed and after.passed < before.passed:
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
