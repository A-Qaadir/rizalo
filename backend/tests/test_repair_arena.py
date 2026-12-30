"""Phase 6e — Repair Arena: multi-candidate verification + winner pick.

The arena wraps IndependentVerifier, so we need a real Docker runtime
for the end-to-end path (same as PR #9's test_full_repair_verify_memory_loop).
We also cover the ranking ladder with a stub verifier so the sort
logic is exercised independently of Docker.
"""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.models.identity import Tenant
from app.models.repair import ArenaEntry, ArenaRun, RepairCandidate
from app.models.repository import RepoRevision, Repository
from app.models.testing import Investigation
from app.repair.arena import (
    RepairArena,
    _count_lines,
    _extract_changed_files,
)

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


def _docker_available() -> bool:
    docker = shutil.which("docker")
    if not docker:
        return False
    try:
        subprocess.run(
            [docker, "version", "--format", "{{.Server.Version}}"],
            check=True, capture_output=True, timeout=5,
        )
        return True
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


docker_only = pytest.mark.skipif(
    not _docker_available(), reason="docker unreachable"
)


# ---- unit: diff parsing helpers ----


def test_extract_changed_files_handles_dev_null_and_b_prefix() -> None:
    diff = (
        "--- /dev/null\n"
        "+++ b/new.py\n"
        "--- a/old.py\n"
        "+++ b/old.py\n"
    )
    assert _extract_changed_files(diff) == ["new.py", "old.py"]


def test_arena_refuses_cross_tenant_candidate(tenant_repo_investigation) -> None:
    """A RepairCandidate from another tenant must raise before any DB
    writes, not silently land as cross-tenant evidence."""
    tenant_id, repo_id, rev_id, inv_id = tenant_repo_investigation
    other_tenant = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=other_tenant, slug=f"o-{other_tenant.hex[:6]}", display_name="other"))
        s.commit()
    try:
        with SessionLocal() as s:
            cross = RepairCandidate(
                tenant_id=other_tenant,
                investigation_id=inv_id,
                source="manual",
                summary="x", rationale="y", diff=_GOOD_DIFF,
                status="proposed",
            )
            s.add(cross); s.commit(); s.refresh(cross)
            repo = s.get(Repository, repo_id)
            rev = s.get(RepoRevision, rev_id)
            with pytest.raises(ValueError, match="tenant"):
                RepairArena(s, None).run(
                    repository=repo, revision=rev,
                    investigation_id=inv_id,
                    source_workspace=FIXTURE,
                    candidates=[cross],
                )
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": other_tenant})


def test_count_lines_ignores_file_headers() -> None:
    diff = (
        "--- a/x.py\n"
        "+++ b/x.py\n"
        "@@ -1,2 +1,2 @@\n"
        "-old\n"
        "+new1\n"
        "+new2\n"
    )
    added, removed = _count_lines(diff)
    assert added == 2 and removed == 1


# ---- unit: ranking ladder with a stub verifier ----


class _StubOutcome:
    def __init__(self, verdict: str, notes: str = "") -> None:
        self.verdict = verdict
        self.notes = notes
        self.before_run_id = None
        self.after_run_id = None
        self.verification_run_id = None


class _StubVerifier:
    """A verifier that returns predetermined verdicts by candidate id.
    Replaces the real IndependentVerifier in rank-ladder tests so we
    don't need Docker for every case."""

    def __init__(self, verdicts: dict[UUID, str]) -> None:
        self._verdicts = verdicts

    def verify(self, *, repair: RepairCandidate, **_kw):
        return _StubOutcome(self._verdicts[repair.id])


@pytest.fixture()
def tenant_repo_investigation():
    tid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"arena-{tid.hex[:6]}", display_name="arena t"))
        s.commit()
    with SessionLocal() as s:
        repo = Repository(
            tenant_id=tid, slug=f"r-{uuid4().hex[:6]}", display_name="arena repo",
            url="https://example.com/a.git", default_branch="main", status="registered",
        )
        rev = RepoRevision(repository=repo, tenant_id=tid, commit_sha="0" * 40, branch="main")
        s.add_all([repo, rev]); s.commit(); s.refresh(repo); s.refresh(rev)
        # Minimal investigation; test_run is required but we don't use
        # it directly in these tests.
        from app.models.testing import TestResult, TestRun
        run = TestRun(
            tenant_id=tid, repository_id=repo.id, revision_id=rev.id,
            command="pytest", status="failed", duration_seconds=1.0,
            total=1, passed=0, failed=1, errored=0, skipped=0,
        )
        s.add(run); s.commit(); s.refresh(run)
        tr = TestResult(
            tenant_id=tid,
            test_run_id=run.id,
            classname="tests.test_calc",
            name="test_subtract_handles_order",
            file="tests/test_calc.py",
            line=9,
            outcome="failed",
            duration_seconds=0.1,
            message="AssertionError",
        )
        s.add(tr); s.commit(); s.refresh(tr)
        inv = Investigation(
            tenant_id=tid, test_run_id=run.id, test_result_id=tr.id,
            status="ok", source="heuristic",
        )
        s.add(inv); s.commit(); s.refresh(inv)
        tid_out, rid_out, revid, invid = tid, repo.id, rev.id, inv.id
    try:
        yield tid_out, rid_out, revid, invid
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def _mk_candidate(session, *, tenant_id, investigation_id, diff, age_hours=0.0):
    c = RepairCandidate(
        tenant_id=tenant_id,
        investigation_id=investigation_id,
        source="manual",
        summary="x",
        rationale="y",
        diff=diff,
        status="proposed",
    )
    c.created_at = datetime.now(timezone.utc) - timedelta(hours=age_hours)
    session.add(c); session.commit(); session.refresh(c)
    return c


# A known-good one-line diff against the fixture; applies clean and
# turns the one failing test into a pass.
_GOOD_DIFF = (
    "--- a/src/calc.py\n"
    "+++ b/src/calc.py\n"
    "@@ -8,3 +8,3 @@\n"
    " def subtract(a: int, b: int) -> int:\n"
    "     # Bug: operand order is swapped. Covered by test_subtract_handles_order.\n"
    "-    return b - a\n"
    "+    return a - b\n"
)
_BAD_DIFF = (
    "--- a/src/calc.py\n"
    "+++ b/src/calc.py\n"
    "@@ -8,3 +8,3 @@\n"
    " def subtract(a: int, b: int) -> int:\n"
    "     # Bug: operand order is swapped. Covered by test_subtract_handles_order.\n"
    "-    return b - a\n"
    "+    return 0\n"
)


@docker_only
def test_arena_single_winner_on_real_sandbox(tenant_repo_investigation) -> None:
    tenant_id, repo_id, rev_id, inv_id = tenant_repo_investigation
    from app.sandbox import DockerSandbox
    sandbox = DockerSandbox()
    sandbox.ensure_runner_image()

    with SessionLocal() as s:
        good = _mk_candidate(s, tenant_id=tenant_id, investigation_id=inv_id, diff=_GOOD_DIFF)
        bad = _mk_candidate(s, tenant_id=tenant_id, investigation_id=inv_id, diff=_BAD_DIFF)
        repo = s.get(Repository, repo_id)
        rev = s.get(RepoRevision, rev_id)

        arena = RepairArena(s, sandbox)
        outcome = arena.run(
            repository=repo,
            revision=rev,
            investigation_id=inv_id,
            source_workspace=FIXTURE,
            candidates=[bad, good],  # on purpose: good is second
            walltime_seconds=60,
        )

    assert outcome.status == "completed"
    assert outcome.winner_repair_id == good.id
    assert outcome.ranked_candidate_ids[0] == good.id
    assert outcome.ranked_candidate_ids[1] == bad.id

    with SessionLocal() as s:
        run = s.get(ArenaRun, outcome.arena_run_id)
        assert run.status == "completed"
        assert run.winner_repair_id == good.id
        entries = sorted(run.entries, key=lambda e: e.rank)
        assert entries[0].verdict == "fixed"
        assert entries[0].rank == 1
        assert entries[1].verdict != "fixed"


def test_arena_no_winner_when_all_candidates_fail(tenant_repo_investigation, monkeypatch) -> None:
    tenant_id, repo_id, rev_id, inv_id = tenant_repo_investigation
    with SessionLocal() as s:
        a = _mk_candidate(s, tenant_id=tenant_id, investigation_id=inv_id, diff=_BAD_DIFF)
        b = _mk_candidate(s, tenant_id=tenant_id, investigation_id=inv_id, diff=_BAD_DIFF)
        repo = s.get(Repository, repo_id)
        rev = s.get(RepoRevision, rev_id)

        # Monkeypatch IndependentVerifier.verify to return not_fixed
        # without touching the sandbox.
        from app.repair import arena as arena_mod
        stub = _StubVerifier({a.id: "not_fixed", b.id: "not_fixed"})
        monkeypatch.setattr(arena_mod, "IndependentVerifier", lambda *_a, **_kw: stub)

        outcome = RepairArena(s, None).run(
            repository=repo,
            revision=rev,
            investigation_id=inv_id,
            source_workspace=FIXTURE,
            candidates=[a, b],
            walltime_seconds=60,
        )

    assert outcome.status == "no_winner"
    assert outcome.winner_repair_id is None
    assert "No candidate reached verdict=fixed" in outcome.winner_rationale


def test_arena_tiebreak_prefers_lower_risk_then_smaller_diff(tenant_repo_investigation, monkeypatch) -> None:
    """Both candidates are 'fixed'. The arena should pick the one with
    the lower risk score; if risk tied, the smaller diff; if that tied,
    the older candidate."""
    tenant_id, repo_id, rev_id, inv_id = tenant_repo_investigation
    with SessionLocal() as s:
        small = _mk_candidate(
            s, tenant_id=tenant_id, investigation_id=inv_id, diff=_GOOD_DIFF
        )
        # Bigger diff but identical content-wise; the arena's _count_lines
        # treats it as a larger patch via diff_size.
        big = _mk_candidate(
            s,
            tenant_id=tenant_id,
            investigation_id=inv_id,
            diff=_GOOD_DIFF + "\n# fluff\n" * 20,
        )

        from app.repair import arena as arena_mod
        stub_verifier = _StubVerifier({small.id: "fixed", big.id: "fixed"})
        monkeypatch.setattr(arena_mod, "IndependentVerifier", lambda *_a, **_kw: stub_verifier)
        # Make risk scoring return identical scores for both, so the tie
        # falls through to diff size.
        monkeypatch.setattr(
            arena_mod,
            "_score_candidate",
            lambda *_a, **_kw: type("R", (), {"score": 30.0, "band": "moderate"})(),
        )

        repo = s.get(Repository, repo_id)
        rev = s.get(RepoRevision, rev_id)
        outcome = RepairArena(s, None).run(
            repository=repo,
            revision=rev,
            investigation_id=inv_id,
            source_workspace=FIXTURE,
            candidates=[big, small],
            walltime_seconds=60,
        )

    assert outcome.winner_repair_id == small.id
    assert outcome.ranked_candidate_ids[0] == small.id
