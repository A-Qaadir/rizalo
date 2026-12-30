"""Tests for the test runner + investigation engine.

- Unit: JUnit XML parser (happy path, failed case, malformed XML).
- Unit: heuristic ranker on a synthetic TestResult.
- Integration: end-to-end run of the seeded fixture repo inside the
  sandbox, verifying one test passed, one failed, one hypothesis
  references the correct source file with the correct line.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.models.identity import Tenant
from app.models.repository import RepoRevision, Repository
from app.sandbox import DockerSandbox
from app.testing.investigate import HeuristicRanker
from app.testing.junit import parse_junit_xml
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


# ---- unit: parser ----


_PASSING_XML = """<?xml version="1.0"?>
<testsuites>
  <testsuite name="pytest" tests="2" failures="1" errors="0" skipped="0" time="0.2">
    <testcase classname="tests.test_calc" name="test_add_returns_sum" file="tests/test_calc.py" line="4" time="0.01"/>
    <testcase classname="tests.test_calc" name="test_subtract_handles_order" file="tests/test_calc.py" line="8" time="0.02">
      <failure message="assert -6 == 6">Traceback stack here
        File "src/calc.py", line 10, in subtract
          return b - a</failure>
    </testcase>
  </testsuite>
</testsuites>
"""


def test_parser_counts_outcomes() -> None:
    suite = parse_junit_xml(_PASSING_XML)
    assert suite.total == 2
    assert suite.passed == 1
    assert suite.failed == 1
    assert suite.results[1].outcome == "failed"
    assert suite.results[1].message == "assert -6 == 6"
    assert "return b - a" in (suite.results[1].traceback or "")


def test_parser_rejects_malformed_xml() -> None:
    with pytest.raises(ValueError, match="malformed junit xml"):
        parse_junit_xml("this is not xml")


# ---- unit: heuristic ranker ----


class _FakeResult:
    def __init__(self, **kw: object) -> None:
        for k, v in kw.items():
            setattr(self, k, v)


def test_heuristic_returns_assertion_hypothesis(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "calc.py").write_text(
        "def subtract(a, b):\n    return b - a\n"
    )
    failing = _FakeResult(
        classname="tests.test_calc",
        name="test_subtract_handles_order",
        file="tests/test_calc.py",
        line=8,
        outcome="failed",
        duration_seconds=0.02,
        message="assert -6 == 6",
        traceback='File "src/calc.py", line 2, in subtract\n    return b - a',
    )
    hyps = HeuristicRanker().investigate(failing, tmp_path, revision_sha="abc1234")  # type: ignore[arg-type]
    assert hyps
    top = hyps[0]
    assert "Assertion" in top.summary
    # Evidence must point to the test and the implicated source.
    evidence_paths = {e.path for e in top.evidence}
    assert "tests/test_calc.py" in evidence_paths
    assert "src/calc.py" in evidence_paths


def test_heuristic_never_lies_when_nothing_matches(tmp_path: Path) -> None:
    failing = _FakeResult(
        classname="x",
        name="y",
        file=None,
        line=None,
        outcome="failed",
        duration_seconds=0.0,
        message="something completely unknown",
        traceback=None,
    )
    hyps = HeuristicRanker().investigate(failing, tmp_path)  # type: ignore[arg-type]
    assert len(hyps) == 1
    assert "not identified" in hyps[0].summary
    assert hyps[0].confidence <= 0.2


# ---- integration: real sandbox + real pytest + real DB ----


def _bootstrap_repo(tenant_id: UUID, workspace: Path) -> tuple[Repository, RepoRevision]:
    """Create a repo + revision row that points at the fixture directory."""
    repo = Repository(
        tenant_id=tenant_id,
        slug=f"fix-{uuid4().hex[:6]}",
        display_name="fixture",
        url="https://github.com/example/fixture.git",
        default_branch="main",
        status="cloned",
    )
    rev = RepoRevision(
        repository=repo,
        tenant_id=tenant_id,
        commit_sha="0" * 40,
        branch="main",
    )
    with SessionLocal() as s:
        s.add_all([repo, rev])
        s.commit()
        s.refresh(repo)
        s.refresh(rev)
    return repo, rev


@pytest.fixture()
def tenant_and_repo():
    tid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"t-{tid.hex[:8]}", display_name="test tenant"))
        s.commit()
    repo, rev = _bootstrap_repo(tid, FIXTURE)
    try:
        yield tid, repo, rev
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


@pytestmark_docker
def test_end_to_end_runs_fixture_pytest_in_sandbox(tenant_and_repo) -> None:
    tenant_id, repo, rev = tenant_and_repo
    sb = DockerSandbox()
    sb.ensure_runner_image()

    with SessionLocal() as s:
        svc = TestRunService(s, sb)
        run_id = svc.run_pytest(
            repository=repo,
            revision=rev,
            workspace_path=FIXTURE,
            walltime_seconds=60,
        )

        from app.models.testing import TestResult, TestRun

        run = s.get(TestRun, run_id)
        assert run is not None
        assert run.status == "failed"
        assert run.total == 2
        assert run.passed == 1
        assert run.failed == 1

        failing = (
            s.query(TestResult)
            .filter(TestResult.test_run_id == run_id, TestResult.outcome == "failed")
            .one()
        )
        assert failing.name == "test_subtract_handles_order"
        assert "AssertionError" in (failing.traceback or "") or "assert" in (failing.message or "")

        hyps = HeuristicRanker().investigate(
            failing, FIXTURE, revision_sha=rev.commit_sha
        )
        assert hyps
        top = hyps[0]
        # The real run's traceback does implicate src/calc.py; verify.
        evidence_paths = {e.path for e in top.evidence}
        assert any("calc.py" in p for p in evidence_paths), (
            f"expected src/calc.py in evidence; got {evidence_paths}"
        )
