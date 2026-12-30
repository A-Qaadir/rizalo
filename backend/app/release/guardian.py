"""Release Guardian \u2014 roll arena + risk into block/warn/pass.

Given a release candidate (ref + commit sha) and the arena run that
verified it, the guardian decides whether to BLOCK, WARN, or PASS.
The decision is deterministic and explainable: one small set of
documented rules evaluated top-to-bottom. Every decision writes a
ReleaseDecision row with:

- decision + rationale (plain-English, keyed to which rule fired)
- risk_score + risk_band (copied from the winning ArenaEntry, if any)
- evidence (JSONB) \u2014 the inputs the decision was made from, so it
  stays auditable even if the arena or the Risk Radar is later
  re-run with different data

Decision rules (first match wins):

1. BLOCK \u2014 arena has no winner at all
     arena.status != 'completed' OR winner_repair_id IS NULL
2. BLOCK \u2014 winner's risk is severe
     winner's risk_band == 'severe' (score >= 75)
3. WARN  \u2014 winner's risk is high
     winner's risk_band == 'high' (50 <= score < 75)
4. WARN  \u2014 winner's verdict is 'fixed' but Radar abstained on every
                graph-using signal (we have no evidence the change is safe)
5. PASS  \u2014 everything else

CLAUDE.md \u00a72 (the golden rule): \"demonstrate what it changed, what
it tested, what evidence supports the result, and what remains
uncertain.\" The guardian is the point where \"what remains
uncertain\" becomes a decision.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import structlog
from sqlalchemy.orm import Session

from app.models.repair import ArenaEntry, ArenaRun, ReleaseDecision
from app.models.repository import Repository

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class GuardianOutcome:
    decision_id: UUID
    decision: str  # block | warn | pass
    rationale: str
    rule: str
    risk_score: float | None
    risk_band: str | None


class ReleaseGuardian:
    def __init__(self, session: Session) -> None:
        self._session = session

    def decide(
        self,
        *,
        repository: Repository,
        release_ref: str,
        commit_sha: str,
        arena: ArenaRun,
    ) -> GuardianOutcome:
        # Multi-tenancy guard: the arena must belong to the same
        # tenant + repository as the release we are guarding, or any
        # evidence we persist is cross-tenant.
        if arena.tenant_id != repository.tenant_id or arena.repository_id != repository.id:
            raise ValueError(
                f"arena {arena.id} does not belong to repository {repository.id} "
                f"(tenant {repository.tenant_id})"
            )

        winner_entry: ArenaEntry | None = None
        if arena.winner_repair_id is not None:
            for e in arena.entries:
                if e.repair_candidate_id == arena.winner_repair_id:
                    winner_entry = e
                    break

        risk_score = winner_entry.risk_score if winner_entry else None
        risk_band = winner_entry.risk_band if winner_entry else None

        decision, rule, rationale = _apply_rules(arena, winner_entry)

        evidence = {
            "arena_id": str(arena.id),
            "arena_status": arena.status,
            "arena_winner_repair_id": (
                str(arena.winner_repair_id) if arena.winner_repair_id else None
            ),
            "winner_verdict": winner_entry.verdict if winner_entry else None,
            "winner_risk_score": risk_score,
            "winner_risk_band": risk_band,
            "entry_count": len(arena.entries),
        }

        row = ReleaseDecision(
            tenant_id=repository.tenant_id,
            repository_id=repository.id,
            release_ref=release_ref,
            commit_sha=commit_sha,
            arena_run_id=arena.id,
            decision=decision,
            risk_score=risk_score,
            risk_band=risk_band,
            rationale=rationale,
            evidence=evidence,
        )
        self._session.add(row)
        self._session.commit()
        self._session.refresh(row)

        logger.info(
            "release_decision_recorded",
            decision_id=str(row.id),
            decision=decision,
            rule=rule,
            risk_band=risk_band,
            commit_sha=commit_sha[:12],
        )
        from app.observability.metrics import release_decisions_total
        release_decisions_total.labels(decision=decision, rule=rule).inc()

        return GuardianOutcome(
            decision_id=row.id,
            decision=decision,
            rationale=rationale,
            rule=rule,
            risk_score=risk_score,
            risk_band=risk_band,
        )


def _apply_rules(
    arena: ArenaRun, winner: ArenaEntry | None
) -> tuple[str, str, str]:
    """Return (decision, rule_name, rationale). First match wins."""
    if arena.status != "completed" or winner is None:
        return (
            "block",
            "no_winner",
            (
                "Blocked: the repair arena did not pick a winner "
                f"(status={arena.status}). There is no evidence this release "
                "candidate fixes the failing tests."
            ),
        )

    if winner.risk_band == "severe":
        return (
            "block",
            "severe_risk",
            (
                "Blocked: winning candidate carries SEVERE release risk "
                f"(score={winner.risk_score:.1f}, band=severe). Review the "
                "Risk Radar signals before overriding."
            ),
        )

    if winner.risk_band == "high":
        return (
            "warn",
            "high_risk",
            (
                "Warning: winning candidate carries HIGH release risk "
                f"(score={winner.risk_score:.1f}, band=high). Recommended: "
                "manual review of the specific signals the radar flagged."
            ),
        )

    if winner.risk_score is None:
        return (
            "warn",
            "no_risk_signal",
            (
                "Warning: winning candidate passed verification but the Risk "
                "Radar produced no score (all signals abstained). The arena "
                "has no evidence either way for release safety."
            ),
        )

    return (
        "pass",
        "pass",
        (
            f"Pass: winning candidate verified as 'fixed' "
            f"(risk={winner.risk_score:.1f}, band={winner.risk_band}). "
            "No guardian rule objects."
        ),
    )
