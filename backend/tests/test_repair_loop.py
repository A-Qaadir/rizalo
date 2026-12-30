"""Phase 5e end-to-end: the close of RIZALO's thesis.

Seeded repo has one real bug (operands swapped in subtract()). The
loop in this test:

  1. Run pytest in sandbox  -> 2 tests, 1 fails (test_subtract_handles_order)
  2. Open an investigation with the heuristic ranker
  3. Build a MANUAL RepairCandidate with the known-good one-line diff
     (so we prove the verifier works WITHOUT depending on a real AI key).
  4. IndependentVerifier re-runs tests on a patched workspace copy,
     using a freshly-constructed sandbox (not the one we used above).
  5. MemoryWriter persists the outcome with the full id chain.

The test asserts:
- verdict == "fixed"
- after-run is a clean 2/0/0/0
- MemoryEntry.payload contains both test_run ids and the repair id
- source workspace on disk is untouched

Also: unit tests for the diff applier (safety + context mismatch).
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.models.identity import Tenant
from app.models.repair import MemoryEntry, RepairCandidate, VerificationRun
from app.models.repository import RepoRevision, Repository
from app.models.testing import Investigation, TestResult, TestRun
from app.repair.memory import record_repair_outcome
from app.repair.propose import manual_candidate
from app.repair.verify import IndependentVerifier, _is_test_path
from app.repair.workspace import PatchError, apply_unified_diff, copy_workspace
from app.sandbox import DockerSandbox
from app.testing.investigate import HeuristicRanker
from app.testing.runner import TestRunService

FIXTURE = Path(__file__).parent / "fixtures" / "sample_repo"


def _docker_available() -> bool:
    docker = shutil.which("docker")
    if not docker:
        return False
    try:
        subprocess.run(
            [docker, "version", "--format", "{{.Server.Version}}"],
            check=True,
            capture_output=True,
            timeout=5,
        )
        return True
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


pytestmark_docker = pytest.mark.skipif(
    not _docker_available(), reason="docker unreachable"
)


# ---- unit: workspace patcher ----


def test_copy_workspace_makes_an_isolated_copy(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.txt").write_text("hello\n")
    dst = copy_workspace(src)
    assert dst.is_dir()
    assert (dst / "a.txt").read_text() == "hello\n"
    (dst / "a.txt").write_text("changed\n")
    # Source untouched.
    assert (src / "a.txt").read_text() == "hello\n"


def test_apply_diff_fixes_the_seeded_calc_bug(tmp_path: Path) -> None:
    # Reproduce the fixture state in a mutable temp dir.
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "calc.py").write_text(
        '"""Tiny module intentionally containing one real bug."""\n'
        "\n"
        "\n"
        "def add(a: int, b: int) -> int:\n"
        "    return a + b\n"
        "\n"
        "\n"
        "def subtract(a: int, b: int) -> int:\n"
        "    # Bug: operand order is swapped. Covered by test_subtract_handles_order.\n"
        "    return b - a\n"
    )
    diff = (
        "--- a/src/calc.py\n"
        "+++ b/src/calc.py\n"
        "@@ -8,3 +8,3 @@\n"
        " def subtract(a: int, b: int) -> int:\n"
        "     # Bug: operand order is swapped. Covered by test_subtract_handles_order.\n"
        "-    return b - a\n"
        "+    return a - b\n"
    )
    result = apply_unified_diff(tmp_path, diff)
    assert result.files_changed == ["src/calc.py"]
    assert "return a - b" in (tmp_path / "src" / "calc.py").read_text()


def test_apply_diff_refuses_path_traversal(tmp_path: Path) -> None:
    (tmp_path / "ok.txt").write_text("x\n")
    diff = (
        "--- a/../etc/passwd\n"
        "+++ b/../etc/passwd\n"
        "@@ -1,1 +1,1 @@\n"
        "-root\n"
        "+pwn\n"
    )
    with pytest.raises(PatchError, match="unsafe"):
        apply_unified_diff(tmp_path, diff)


def test_apply_diff_refuses_symlink_inside_workspace(tmp_path: Path) -> None:
    # Set up: real file + symlink alongside it, both inside the workspace.
    real = tmp_path / "real.py"
    real.write_text("x = 1\n")
    link = tmp_path / "link.py"
    try:
        link.symlink_to(real)
    except (OSError, NotImplementedError):
        pytest.skip("platform cannot create symlinks for this user")

    diff = (
        "--- a/link.py\n"
        "+++ b/link.py\n"
        "@@ -1,1 +1,1 @@\n"
        "-x = 1\n"
        "+x = 2\n"
    )
    with pytest.raises(PatchError, match="symlink"):
        apply_unified_diff(tmp_path, diff)
    # The real file must be untouched.
    assert real.read_text() == "x = 1\n"


def test_apply_diff_creates_a_new_file(tmp_path: Path) -> None:
    diff = (
        "--- /dev/null\n"
        "+++ b/helper.py\n"
        "@@ -0,0 +1,2 @@\n"
        "+def helper():\n"
        "+    return 1\n"
    )
    result = apply_unified_diff(tmp_path, diff)
    assert result.files_changed == ["helper.py"]
    assert (tmp_path / "helper.py").read_text() == "def helper():\n    return 1\n"


def test_apply_diff_deletes_a_file(tmp_path: Path) -> None:
    (tmp_path / "gone.py").write_text("old\n")
    diff = (
        "--- a/gone.py\n"
        "+++ /dev/null\n"
    )
    result = apply_unified_diff(tmp_path, diff)
    assert result.files_changed == ["gone.py"]
    assert not (tmp_path / "gone.py").exists()


@pytest.mark.parametrize(
    "p",
    [
        "tests/test_x.py",
        "src/tests/helper.py",
        "test_foo.py",
        "subpkg/test_bar.py",
        "a/conftest.py",
        "my_test.py",
    ],
)
def test_is_test_path_detects_test_files(p: str) -> None:
    assert _is_test_path(p)


@pytest.mark.parametrize("p", ["src/calc.py", "app/testing/runner.py", "a/b.py"])
def test_is_test_path_does_not_false_positive(p: str) -> None:
    assert not _is_test_path(p)


def test_apply_diff_detects_context_mismatch(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("line 1\nline 2\nline 3\n")
    diff = (
        "--- a/a.py\n"
        "+++ b/a.py\n"
        "@@ -1,3 +1,3 @@\n"
        " line 1\n"
        "-WRONG\n"
        "+line 2b\n"
        " line 3\n"
    )
    with pytest.raises(PatchError, match="mismatch"):
        apply_unified_diff(tmp_path, diff)


# ---- integration: full repair loop ----


@pytest.fixture()
def tenant_and_repo():
    tid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"t-{tid.hex[:8]}", display_name="test tenant"))
        s.commit()
    with SessionLocal() as s:
        repo = Repository(
            tenant_id=tid,
            slug=f"fix-{uuid4().hex[:6]}",
            display_name="fixture",
            url="https://github.com/example/fixture.git",
            default_branch="main",
            status="cloned",
        )
        rev = RepoRevision(
            repository=repo, tenant_id=tid, commit_sha="0" * 40, branch="main"
        )
        s.add_all([repo, rev])
        s.commit()
        s.refresh(repo)
        s.refresh(rev)
        repo_id = repo.id
        rev_id = rev.id
    try:
        yield tid, repo_id, rev_id
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


# The known-good one-line fix for the seeded bug.
_SEEDED_FIX_DIFF = (
    "--- a/src/calc.py\n"
    "+++ b/src/calc.py\n"
    "@@ -8,3 +8,3 @@\n"
    " def subtract(a: int, b: int) -> int:\n"
    "     # Bug: operand order is swapped. Covered by test_subtract_handles_order.\n"
    "-    return b - a\n"
    "+    return a - b\n"
)


@pytestmark_docker
def test_full_repair_verify_memory_loop_on_seeded_bug(tenant_and_repo) -> None:
    tenant_id, repo_id, rev_id = tenant_and_repo
    sb_runner = DockerSandbox()  # pool A: ran the original tests
    sb_runner.ensure_runner_image()
    sb_verifier = DockerSandbox()  # pool B: independent verifier

    # 1. Original test run — records the failure.
    with SessionLocal() as s:
        repo = s.get(Repository, repo_id)
        rev = s.get(RepoRevision, rev_id)
        run_id = TestRunService(s, sb_runner).run_pytest(
            repository=repo,
            revision=rev,
            workspace_path=FIXTURE,
            walltime_seconds=60,
        )
        run = s.get(TestRun, run_id)
        assert run.status == "failed"
        assert run.failed == 1

        failing = (
            s.query(TestResult)
            .filter(TestResult.test_run_id == run_id, TestResult.outcome == "failed")
            .one()
        )

        # 2. Investigation + top hypothesis (heuristic, offline).
        hyps = HeuristicRanker().investigate(
            failing, FIXTURE, revision_sha="0" * 40
        )
        assert hyps
        inv = Investigation(
            tenant_id=tenant_id,
            test_run_id=run_id,
            test_result_id=failing.id,
            status="ok",
            source="heuristic",
        )
        s.add(inv)
        s.commit()

        # 3. Manual (deterministic) repair candidate carrying the known-good diff.
        repair = manual_candidate(
            tenant_id=tenant_id,
            investigation_id=inv.id,
            diff=_SEEDED_FIX_DIFF,
            summary="fix swapped operands in subtract()",
            rationale="change `return b - a` to `return a - b`",
        )
        s.add(repair)
        s.commit()
        s.refresh(repair)
        repair_id = repair.id

    # 4. Independent verifier — separate sandbox instance, separate session.
    with SessionLocal() as s:
        repo = s.get(Repository, repo_id)
        rev = s.get(RepoRevision, rev_id)
        repair = s.get(RepairCandidate, repair_id)
        verifier = IndependentVerifier(s, sb_verifier)
        outcome = verifier.verify(
            repository=repo,
            revision=rev,
            source_workspace=FIXTURE,
            repair=repair,
            walltime_seconds=60,
        )

    assert outcome.verdict == "fixed", outcome.notes
    assert outcome.before_run_id is not None
    assert outcome.after_run_id is not None

    # 5. Source workspace on disk must be untouched.
    assert "return b - a" in (FIXTURE / "src" / "calc.py").read_text()

    # 6. Verification row and after-run reflect reality.
    with SessionLocal() as s:
        vr = (
            s.query(VerificationRun)
            .filter(VerificationRun.repair_candidate_id == repair_id)
            .one()
        )
        assert vr.verdict == "fixed"
        after = s.get(TestRun, outcome.after_run_id)
        assert after is not None
        assert after.total == 2
        assert after.passed == 2
        assert after.failed == 0

        # 7. Memory write — the self-describing record.
        repair = s.get(RepairCandidate, repair_id)
        repo = s.get(Repository, repo_id)
        entry_id = record_repair_outcome(
            s, repository=repo, repair=repair, verification=vr
        )
        entry = s.get(MemoryEntry, entry_id)
        assert entry is not None
        assert entry.kind == "repair_outcome"
        assert "fixed" in entry.title
        assert entry.payload["verdict"] == "fixed"
        assert entry.payload["test_run_before_id"] == str(outcome.before_run_id)
        assert entry.payload["test_run_after_id"] == str(outcome.after_run_id)
        assert entry.payload["repair_source"] == "manual"
