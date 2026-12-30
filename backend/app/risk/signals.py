"""Individual risk signals.

Each signal is a small function that takes a RiskInput and returns a
SignalScore \u2014 a 0..100 score, a weight (how much the final report
leans on this signal when it is confident), and a plain-English
explanation that is surfaced in the final report.

The signals here are deliberately deterministic and explainable. No ML.
CLAUDE.md \u00a76: "Risk Radar with explainable heuristics (ML only when
justified)".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.repair import MemoryEntry
from app.models.runtime import RuntimeSpan
from app.testing.impact import ImportGraph, build_import_graph
from app.testing.paths import is_test_path

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True)
class SignalScore:
    name: str
    score: float  # 0..100
    weight: float  # 0..1, how confident this signal is in its own output
    explanation: str
    evidence: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class RiskInput:
    tenant_id: UUID
    repository_id: UUID
    changed_files: list[str]
    lines_added: int
    lines_removed: int
    workspace: "Path"


# ----- individual signals -----


def size_signal(inp: RiskInput) -> SignalScore:
    """Churn-based risk: more lines changed \u2192 higher chance of regression.

    Thresholds roughly match industry change-failure buckets. No weight
    cliff \u2014 the curve is continuous so a 51-line patch is barely
    different from 49."""
    total = inp.lines_added + inp.lines_removed
    files = len(inp.changed_files)
    # Logistic-ish shape: 0 lines -> 0, 50 lines -> ~30, 200 lines -> ~70,
    # 1000+ lines -> ~95. Files add a secondary bump.
    score = _clamp(total * 0.4 + max(0, files - 1) * 5, 0.0, 95.0)
    explanation = (
        f"{total} line(s) changed across {files} file(s). "
        + ("Small focused patches rarely regress."
           if total < 50 else
           "Larger patches carry proportionally more risk.")
    )
    return SignalScore(
        name="change_size",
        score=score,
        weight=0.8,
        explanation=explanation,
        evidence=[{"lines_added": inp.lines_added,
                   "lines_removed": inp.lines_removed,
                   "files": files}],
    )


def blast_radius_signal(inp: RiskInput, graph: ImportGraph | None = None) -> SignalScore:
    """How many files transitively depend on the changed set.

    Uses the import graph the change-impact analyser already builds.
    A leaf utility used by a single caller is low risk; a core config
    reached by 80% of the codebase is high risk."""
    if graph is None:
        graph = build_import_graph(inp.workspace)

    reachable: set[str] = set()
    frontier = [f for f in inp.changed_files if f.endswith(".py")]
    seen = set(frontier)
    while frontier:
        current = frontier.pop()
        reachable.add(current)
        for importer in graph.importers_of(current):
            if importer not in seen:
                seen.add(importer)
                frontier.append(importer)

    total_py = max(len(graph.imports), 1)
    ratio = len(reachable) / total_py
    # Linear until 20% of the codebase, saturating after.
    score = _clamp(ratio * 400, 0.0, 95.0)
    explanation = (
        f"{len(reachable)} of {total_py} python file(s) "
        f"({ratio * 100:.1f}%) transitively depend on the changed files."
    )
    return SignalScore(
        name="blast_radius",
        score=score,
        weight=0.9 if total_py >= 10 else 0.5,  # tiny repos give a noisy ratio
        explanation=explanation,
        evidence=[{"reachable_file_count": len(reachable),
                   "repo_py_file_count": total_py}],
    )


def test_coverage_signal(inp: RiskInput, graph: ImportGraph | None = None) -> SignalScore:
    """Ratio of selected tests to total tests in the repo.

    Low selected / high total is the specific worst case ("the change
    touches code almost no test exercises"). High selected / low total
    is best. If there are zero tests in the repo at all, the signal
    abstains with weight=0."""
    if graph is None:
        graph = build_import_graph(inp.workspace)

    all_tests = [f for f in graph.imports if is_test_path(f)]
    total_tests = len(all_tests)

    # Reverse-BFS from changed files to find exercising tests.
    frontier = [f for f in inp.changed_files if f.endswith(".py")]
    seen = set(frontier)
    exercising_tests: set[str] = set()
    while frontier:
        current = frontier.pop()
        for importer in graph.importers_of(current):
            if importer not in seen:
                seen.add(importer)
                frontier.append(importer)
                if is_test_path(importer):
                    exercising_tests.add(importer)

    if total_tests == 0:
        return SignalScore(
            name="test_coverage",
            score=80.0,  # absence of tests is itself a risk
            weight=0.6,
            explanation="No tests found in the repository.",
            evidence=[{"exercising_tests": 0, "total_tests": 0}],
        )

    coverage_ratio = len(exercising_tests) / total_tests
    score = _clamp((1.0 - coverage_ratio) * 90.0, 5.0, 95.0)
    explanation = (
        f"{len(exercising_tests)} of {total_tests} test file(s) "
        f"exercise the changed code ({coverage_ratio * 100:.1f}% coverage)."
    )
    return SignalScore(
        name="test_coverage",
        score=score,
        weight=0.9,
        explanation=explanation,
        evidence=[{"exercising_tests": sorted(exercising_tests),
                   "total_tests": total_tests}],
    )


def prior_regression_signal(
    session: Session,
    inp: RiskInput,
    *,
    lookback_days: int = 180,
) -> SignalScore:
    """How often MemoryEntry rows marked `regressed` land near these files.

    Reads only within the caller's tenant (the ORM relationship is
    tenant-scoped) and limits to the last N days. A signal with zero
    hits abstains (weight=0.2) rather than falsely declaring 'safe'."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    stmt = (
        select(MemoryEntry)
        .where(
            MemoryEntry.tenant_id == inp.tenant_id,
            MemoryEntry.repository_id == inp.repository_id,
            MemoryEntry.kind == "repair_outcome",
            MemoryEntry.created_at >= cutoff,
        )
    )
    entries = session.execute(stmt).scalars().all()

    # Count hits whose payload's verdict is 'regressed' AND whose evidence
    # trail touches one of the changed files. For now we look at the
    # memory entry body + title (coarse but explainable); payload fidelity
    # will improve once Phase 6e wires richer evidence ids.
    matches: list[dict] = []
    for e in entries:
        if (e.payload or {}).get("verdict") != "regressed":
            continue
        for cf in inp.changed_files:
            if cf in (e.body or "") or cf in (e.title or ""):
                matches.append({"memory_id": str(e.id), "file": cf})
                break

    hits = len(matches)
    if hits == 0:
        return SignalScore(
            name="prior_regressions",
            score=20.0,
            weight=0.2,
            explanation=(
                f"No `regressed` memory entries touching these files in the "
                f"last {lookback_days} day(s)."
            ),
        )

    # Each hit is a real past regression on code we're about to touch again.
    score = _clamp(30.0 + hits * 20.0, 30.0, 95.0)
    return SignalScore(
        name="prior_regressions",
        score=score,
        weight=0.9,
        explanation=(
            f"{hits} past `regressed` outcome(s) touched these file(s) in "
            f"the last {lookback_days} day(s)."
        ),
        evidence=matches,
    )


def runtime_error_signal(
    session: Session,
    inp: RiskInput,
    *,
    lookback_hours: int = 24,
) -> SignalScore:
    """ERROR-span count in the last N hours on the repo. Attribution
    to specific changed files is deliberately conservative: we only
    report the repo-wide error rate, since false-crediting a
    changed file for an unrelated error would undermine the whole
    Radar's trustworthiness."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    error_count, total_count = session.execute(
        select(
            func.count().filter(RuntimeSpan.status_code == "ERROR"),
            func.count(),
        ).where(
            RuntimeSpan.tenant_id == inp.tenant_id,
            RuntimeSpan.repository_id == inp.repository_id,
            RuntimeSpan.received_at >= cutoff,
        )
    ).one()

    if total_count == 0:
        return SignalScore(
            name="runtime_errors",
            score=25.0,
            weight=0.1,
            explanation=(
                f"No runtime spans ingested in the last {lookback_hours}h; "
                "cannot estimate runtime health."
            ),
        )

    rate = error_count / total_count
    score = _clamp(rate * 100.0, 5.0, 95.0)
    return SignalScore(
        name="runtime_errors",
        score=score,
        weight=0.7,
        explanation=(
            f"Runtime ERROR rate over the last {lookback_hours}h is "
            f"{error_count}/{total_count} spans ({rate * 100:.1f}%)."
        ),
        evidence=[{"error_spans": error_count, "total_spans": total_count}],
    )


# ----- helpers -----


def _clamp(v: float, lo: float, hi: float) -> float:
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v
