"""Compose risk signals into a single explainable report."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy.orm import Session

from app.risk.signals import (
    RiskInput,
    SignalScore,
    blast_radius_signal,
    prior_regression_signal,
    runtime_error_signal,
    size_signal,
    test_coverage_signal,
)
from app.testing.impact import build_import_graph

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class RiskReport:
    score: float  # 0..100
    band: str  # "low" | "moderate" | "high" | "severe"
    signals: list[SignalScore]
    recommendations: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "score": round(self.score, 1),
            "band": self.band,
            "signals": [
                {
                    "name": s.name,
                    "score": round(s.score, 1),
                    "weight": s.weight,
                    "explanation": s.explanation,
                    "evidence": s.evidence,
                }
                for s in self.signals
            ],
            "recommendations": list(self.recommendations),
        }


def _band(score: float) -> str:
    if score < 25:
        return "low"
    if score < 50:
        return "moderate"
    if score < 75:
        return "high"
    return "severe"


class RiskScorer:
    """Runs every signal and composes a weighted-average score.

    Weights are per-signal (set by each signal based on its own
    confidence \u2014 e.g. a tiny-repo blast-radius has weight 0.5
    because the ratio is noisy at that size). Zero-weight signals
    are kept in the report (so the UI shows the abstention) but
    do not move the score."""

    def __init__(
        self,
        session: Session,
        *,
        tenant_id: UUID,
        repository_id: UUID,
    ) -> None:
        self._session = session
        self._tenant_id = tenant_id
        self._repository_id = repository_id

    def score(
        self,
        *,
        changed_files: list[str],
        workspace: Path,
        lines_added: int,
        lines_removed: int,
    ) -> RiskReport:
        inp = RiskInput(
            tenant_id=self._tenant_id,
            repository_id=self._repository_id,
            changed_files=changed_files,
            lines_added=lines_added,
            lines_removed=lines_removed,
            workspace=workspace,
        )
        # Build the graph once; the three graph-using signals reuse it.
        graph = build_import_graph(workspace)

        signals: list[SignalScore] = [
            size_signal(inp),
            blast_radius_signal(inp, graph),
            test_coverage_signal(inp, graph),
            prior_regression_signal(self._session, inp),
            runtime_error_signal(self._session, inp),
        ]

        weighted_total = sum(s.score * s.weight for s in signals)
        total_weight = sum(s.weight for s in signals)
        composite = weighted_total / total_weight if total_weight else 0.0
        band = _band(composite)

        recs: list[str] = []
        for s in signals:
            if s.score >= 70 and s.weight >= 0.5:
                recs.append(
                    f"{s.name}: {s.explanation} \u2014 consider "
                    f"{_recommendation_for(s.name)}."
                )

        logger.info(
            "risk_report",
            repository_id=str(self._repository_id),
            score=round(composite, 1),
            band=band,
            signal_count=len(signals),
        )
        return RiskReport(
            score=composite,
            band=band,
            signals=signals,
            recommendations=recs,
        )


def _recommendation_for(signal_name: str) -> str:
    return {
        "change_size": "splitting this into smaller patches",
        "blast_radius": "an extra pair of reviewer eyes on the widely-used file(s)",
        "test_coverage": "adding tests that exercise the changed code before merging",
        "prior_regressions": "re-reading the past memory entries before approving",
        "runtime_errors": "waiting for current runtime errors to settle or triaging them first",
    }.get(signal_name, "a cautious manual review")
