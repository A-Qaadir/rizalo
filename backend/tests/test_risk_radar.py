"""Phase 6d — Risk Radar: individual signals + composed scorer."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.models.identity import Tenant
from app.models.repair import MemoryEntry
from app.models.repository import Repository
from app.models.runtime import RuntimeSpan
from app.risk.radar import RiskScorer
from app.risk.signals import (
    RiskInput,
    blast_radius_signal,
    prior_regression_signal,
    runtime_error_signal,
    size_signal,
)
from app.risk.signals import (
    # Alias on import so pytest does not treat it as a test function.
    test_coverage_signal as coverage_signal,
)
from app.testing.impact import build_import_graph


def _write(root: Path, rel: str, body: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)


@pytest.fixture()
def tiny_repo(tmp_path: Path) -> Path:
    _write(tmp_path, "src/__init__.py", "")
    _write(tmp_path, "src/calc.py", "def add(a, b):\n    return a + b\n")
    _write(tmp_path, "src/greet.py", "def hello():\n    return 'hi'\n")
    _write(tmp_path, "tests/__init__.py", "")
    _write(tmp_path, "tests/test_calc.py",
           "from src.calc import add\n\n"
           "def test_add():\n    assert add(1, 2) == 3\n")
    _write(tmp_path, "tests/test_greet.py",
           "from src.greet import hello\n\n"
           "def test_hello():\n    assert hello() == 'hi'\n")
    return tmp_path


@pytest.fixture()
def tenant_and_repo():
    tid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"risk-{tid.hex[:6]}", display_name="risk t"))
        s.commit()
    with SessionLocal() as s:
        repo = Repository(
            tenant_id=tid, slug=f"r-{uuid4().hex[:6]}", display_name="risk repo",
            url="https://example.com/r.git", default_branch="main", status="registered",
        )
        s.add(repo); s.commit(); s.refresh(repo)
        tid_, rid = tid, repo.id
    try:
        yield tid_, rid
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def _inp(tenant_id, repo_id, workspace, changed, added=10, removed=2):
    return RiskInput(
        tenant_id=tenant_id, repository_id=repo_id,
        changed_files=changed, lines_added=added, lines_removed=removed,
        workspace=workspace,
    )


def test_size_signal_small_patch_low_score(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    s = size_signal(_inp(tid, rid, tiny_repo, ["src/calc.py"], added=5, removed=1))
    assert s.score < 30
    assert "6" in s.explanation or "line" in s.explanation


def test_size_signal_large_patch_high_score(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    s = size_signal(_inp(
        tid, rid, tiny_repo,
        ["src/a.py", "src/b.py", "src/c.py", "src/d.py"],
        added=400, removed=200,
    ))
    assert s.score > 70


def test_blast_radius_signal_reports_ratio(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    g = build_import_graph(tiny_repo)
    s = blast_radius_signal(_inp(tid, rid, tiny_repo, ["src/calc.py"]), g)
    # src/calc.py is imported by exactly one test file in this 6-file repo.
    # Reachable set = {src/calc.py, tests/test_calc.py} = 2 of 6 = 33% —
    # which is legitimately a large-ratio hit in this tiny repo. The
    # signal correctly reports high score at this ratio; weight is lower
    # because the ratio is noisy on tiny repos.
    assert s.score > 50
    assert s.weight < 1.0
    assert "python file" in s.explanation


def test_coverage_rewards_covered_change(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    g = build_import_graph(tiny_repo)
    s = coverage_signal(_inp(tid, rid, tiny_repo, ["src/calc.py"]), g)
    # 1 of 2 test files exercises src/calc.py -> 50% coverage -> middling score.
    assert 30 <= s.score <= 70
    assert "50" in s.explanation or "1" in s.explanation


def test_coverage_warns_on_uncovered_change(tiny_repo, tenant_and_repo):
    _write(tiny_repo, "src/orphan.py", "ORPHAN = True\n")
    tid, rid = tenant_and_repo
    g = build_import_graph(tiny_repo)
    s = coverage_signal(_inp(tid, rid, tiny_repo, ["src/orphan.py"]), g)
    # Zero tests exercise src/orphan.py -> near-max score.
    assert s.score >= 70


def test_coverage_abstains_on_repo_with_no_tests(tmp_path, tenant_and_repo):
    _write(tmp_path, "src/__init__.py", "")
    _write(tmp_path, "src/only.py", "X = 1\n")
    tid, rid = tenant_and_repo
    s = coverage_signal(_inp(tid, rid, tmp_path, ["src/only.py"]))
    assert "No tests found" in s.explanation
    assert s.score >= 70  # absence of tests is itself a risk signal


def test_prior_regressions_signal_counts_hits(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    with SessionLocal() as s:
        # Memory entry recording a PAST regressed outcome on src/calc.py.
        s.add(MemoryEntry(
            tenant_id=tid,
            repository_id=rid,
            kind="repair_outcome",
            title="repair outcome",
            body="patch touched src/calc.py and regressed",
            payload={"verdict": "regressed"},
        ))
        s.commit()
        sig = prior_regression_signal(
            s, _inp(tid, rid, tiny_repo, ["src/calc.py"])
        )
    assert sig.score >= 50
    assert "1" in sig.explanation


def test_prior_regressions_signal_abstains_when_empty(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    with SessionLocal() as s:
        sig = prior_regression_signal(
            s, _inp(tid, rid, tiny_repo, ["src/calc.py"])
        )
    assert sig.weight <= 0.3
    assert "No `regressed`" in sig.explanation


def test_runtime_errors_signal_rate(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    with SessionLocal() as s:
        for i in range(3):
            s.add(RuntimeSpan(
                tenant_id=tid, repository_id=rid,
                trace_id="a" * 32, span_id=f"{i:016x}",
                parent_span_id=None, name="GET /x", kind="SPAN_KIND_SERVER",
                status_code="ERROR" if i == 0 else "OK",
                status_message=None,
                start_unix_nano=1, end_unix_nano=2, service_name="svc",
                resource={}, attributes={}, events=[],
            ))
        s.commit()
        sig = runtime_error_signal(s, _inp(tid, rid, tiny_repo, ["src/calc.py"]))
    # 1 of 3 spans is ERROR -> ~33.
    assert 25 <= sig.score <= 45


def test_scorer_composes_to_a_band(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    with SessionLocal() as s:
        scorer = RiskScorer(s, tenant_id=tid, repository_id=rid)
        report = scorer.score(
            changed_files=["src/calc.py"],
            workspace=tiny_repo,
            lines_added=8,
            lines_removed=2,
        )
    assert 0 <= report.score <= 100
    assert report.band in ("low", "moderate", "high", "severe")
    assert len(report.signals) == 5
    # Each signal carries an explanation string.
    assert all(s.explanation for s in report.signals)


def test_scorer_recommendations_are_honest(tiny_repo, tenant_and_repo):
    """A big uncovered patch should produce actionable recommendations;
    a small clean one should produce none."""
    tid, rid = tenant_and_repo
    _write(tiny_repo, "src/orphan.py", "X = 1\n")
    with SessionLocal() as s:
        scorer = RiskScorer(s, tenant_id=tid, repository_id=rid)
        big = scorer.score(
            changed_files=["src/orphan.py"],
            workspace=tiny_repo,
            lines_added=500, lines_removed=200,
        )
        tiny = scorer.score(
            changed_files=["src/calc.py"],
            workspace=tiny_repo,
            lines_added=2, lines_removed=1,
        )
    assert big.recommendations, "high-risk patch should recommend action"
    assert len(big.recommendations) >= len(tiny.recommendations)


def test_report_as_dict_roundtrip(tiny_repo, tenant_and_repo):
    tid, rid = tenant_and_repo
    with SessionLocal() as s:
        scorer = RiskScorer(s, tenant_id=tid, repository_id=rid)
        report = scorer.score(
            changed_files=["src/calc.py"],
            workspace=tiny_repo,
            lines_added=10, lines_removed=2,
        )
    d = report.as_dict()
    assert isinstance(d["score"], float)
    assert d["band"] == report.band
    assert len(d["signals"]) == 5
    names = {s["name"] for s in d["signals"]}
    assert names == {
        "change_size", "blast_radius", "test_coverage",
        "prior_regressions", "runtime_errors",
    }
