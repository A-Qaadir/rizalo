"""Repair Arena \u2014 verify several candidates and pick a winner.

Given N proposed RepairCandidates, the arena:

1. Verifies each one independently (reusing IndependentVerifier,
   which already uses a separate sandbox instance from the proposer).
2. Scores each surviving "fixed" candidate with the Risk Radar on
   the patched workspace.
3. Picks a winner by a strict, documented tie-break ladder:
       verdict=fixed beats everything else
       lower risk score wins
       smaller diff wins
   Ties beyond that fall back to the candidate's created_at (older first).
4. Persists an ArenaRun + one ArenaEntry per candidate with rank,
   verdict, risk, and notes \u2014 the full comparison trail stays
   queryable, which is the whole point of the Arena (CLAUDE.md
   golden rule: demonstrate the evidence).

If NO candidate reaches verdict=fixed, status=no_winner and
winner_repair_id stays NULL \u2014 we never fabricate a winner.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy.orm import Session

from app.models.repair import ArenaEntry, ArenaRun, RepairCandidate, VerificationRun
from app.models.repository import RepoRevision, Repository
from app.repair.verify import IndependentVerifier, VerificationOutcome
from app.repair.workspace import PatchError, apply_unified_diff, copy_workspace
from app.risk.radar import RiskReport, RiskScorer
from app.sandbox import DockerSandbox

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ArenaOutcome:
    arena_run_id: UUID
    winner_repair_id: UUID | None
    winner_rationale: str
    status: str  # completed | no_winner
    ranked_candidate_ids: list[UUID]


class RepairArena:
    """Runs the arena. Owns a verifier (and therefore a verifier
    sandbox); callers pass the candidates and workspace."""

    def __init__(self, session: Session, verifier_sandbox: DockerSandbox) -> None:
        self._session = session
        self._sandbox = verifier_sandbox

    def run(
        self,
        *,
        repository: Repository,
        revision: RepoRevision,
        investigation_id: UUID,
        source_workspace: Path,
        candidates: list[RepairCandidate],
        test_path: str = "tests",
        walltime_seconds: int = 60,
    ) -> ArenaOutcome:
        if not candidates:
            raise ValueError("arena requires at least one candidate")

        # Multi-tenancy guard: a RepairCandidate from another tenant or
        # another investigation must NEVER be written into this arena —
        # the ArenaEntry rows would carry this arena's tenant_id but a
        # cross-tenant FK, which breaks every tenant-scoped join.
        for cand in candidates:
            if cand.tenant_id != repository.tenant_id:
                raise ValueError(
                    f"candidate {cand.id} belongs to tenant {cand.tenant_id}; "
                    f"arena is scoped to {repository.tenant_id}"
                )
            if cand.investigation_id != investigation_id:
                raise ValueError(
                    f"candidate {cand.id} belongs to investigation "
                    f"{cand.investigation_id}; arena is for {investigation_id}"
                )

        arena = ArenaRun(
            tenant_id=repository.tenant_id,
            repository_id=repository.id,
            investigation_id=investigation_id,
            status="running",
        )
        self._session.add(arena)
        self._session.flush()

        try:
            return self._run_body(
                arena,
                repository=repository,
                revision=revision,
                source_workspace=source_workspace,
                candidates=candidates,
                test_path=test_path,
                walltime_seconds=walltime_seconds,
            )
        except Exception:
            # Don't leave the row forever in `running`.
            arena.status = "error"
            try:
                self._session.commit()
            except Exception:  # noqa: BLE001 — best-effort cleanup
                self._session.rollback()
            raise

    def _run_body(
        self,
        arena: ArenaRun,
        *,
        repository: Repository,
        revision: RepoRevision,
        source_workspace: Path,
        candidates: list[RepairCandidate],
        test_path: str,
        walltime_seconds: int,
    ) -> ArenaOutcome:
        verifier = IndependentVerifier(self._session, self._sandbox)
        scorer = RiskScorer(
            self._session,
            tenant_id=repository.tenant_id,
            repository_id=repository.id,
        )

        # Per-candidate outcome + score. We score ALL candidates (even
        # failing ones) so the arena entry carries the risk dimension
        # even for a rejected proposal \u2014 evidence over absence.
        rows: list[dict] = []
        for cand in candidates:
            outcome = verifier.verify(
                repository=repository,
                revision=revision,
                source_workspace=source_workspace,
                repair=cand,
                test_path=test_path,
                walltime_seconds=walltime_seconds,
            )
            risk = _score_candidate(cand, source_workspace, scorer)
            rows.append(
                {
                    "candidate": cand,
                    "outcome": outcome,
                    "risk": risk,
                    # Use the verification run id the verifier just wrote,
                    # not a latest-created lookup — the latter is a race
                    # surface if the same candidate is verified twice.
                    "verification_run_id": outcome.verification_run_id,
                }
            )

        # Sort by the ladder. All sort keys are numeric so a stable
        # tie-break by created_at falls through naturally.
        def _sort_key(r: dict) -> tuple[int, float, int, float]:
            o: VerificationOutcome = r["outcome"]
            risk: RiskReport | None = r["risk"]
            cand: RepairCandidate = r["candidate"]
            verdict_rank = {"fixed": 0, "not_fixed": 1, "regressed": 2, "error": 3}.get(
                o.verdict, 4
            )
            risk_score = risk.score if risk else 100.0
            diff_bytes = len(cand.diff or "")
            age = cand.created_at.timestamp() if cand.created_at else 0.0
            return (verdict_rank, risk_score, diff_bytes, age)

        rows.sort(key=_sort_key)

        # Persist one entry per candidate in sorted order.
        winner_candidate_id: UUID | None = None
        winner_notes: str = ""
        for i, r in enumerate(rows, start=1):
            cand: RepairCandidate = r["candidate"]
            outcome: VerificationOutcome = r["outcome"]
            risk: RiskReport | None = r["risk"]
            entry = ArenaEntry(
                tenant_id=repository.tenant_id,
                arena_run_id=arena.id,
                repair_candidate_id=cand.id,
                verification_run_id=r["verification_run_id"],
                verdict=outcome.verdict,
                risk_score=risk.score if risk else None,
                risk_band=risk.band if risk else None,
                diff_size=len(cand.diff or ""),
                rank=i,
                notes=outcome.notes,
            )
            self._session.add(entry)

        # Pick the winner \u2014 only if it actually passed.
        best = rows[0]
        if best["outcome"].verdict == "fixed":
            winner_candidate_id = best["candidate"].id
            risk: RiskReport | None = best["risk"]
            winner_notes = (
                f"Chose this candidate because it was the only/best to reach "
                f"verdict=fixed"
                + (
                    f", at risk score {risk.score:.1f} (band={risk.band}), "
                    f"diff {len(best['candidate'].diff)} bytes."
                    if risk
                    else "."
                )
            )
            arena.status = "completed"
        else:
            winner_notes = (
                f"No candidate reached verdict=fixed; best was "
                f"'{best['outcome'].verdict}' with notes: {best['outcome'].notes}"
            )
            arena.status = "no_winner"

        arena.winner_repair_id = winner_candidate_id
        arena.winner_rationale = winner_notes
        self._session.commit()

        logger.info(
            "arena_run_recorded",
            arena_id=str(arena.id),
            status=arena.status,
            candidate_count=len(candidates),
            winner=str(winner_candidate_id) if winner_candidate_id else None,
        )
        from app.observability.metrics import arena_runs_total
        arena_runs_total.labels(status=arena.status).inc()

        return ArenaOutcome(
            arena_run_id=arena.id,
            winner_repair_id=winner_candidate_id,
            winner_rationale=winner_notes,
            status=arena.status,
            ranked_candidate_ids=[r["candidate"].id for r in rows],
        )


def _score_candidate(
    cand: RepairCandidate,
    source_workspace: Path,
    scorer: RiskScorer,
) -> RiskReport | None:
    """Score the candidate against the PATCHED workspace so added files
    show up in the import graph and removed files don't inflate blast
    radius. We copy the workspace (never mutate source), apply the diff
    in-place on the copy, and point the scorer at that. If apply fails
    for any reason, we fall back to the source workspace — scoring is
    best-effort evidence, not a blocker."""
    patched_root: Path | None = None
    try:
        changed = _extract_changed_files(cand.diff or "")
        if not changed:
            return None
        added, removed = _count_lines(cand.diff or "")
        try:
            patched_root = copy_workspace(source_workspace)
            apply_unified_diff(patched_root, cand.diff)
            scoring_ws = patched_root
        except (PatchError, OSError):
            scoring_ws = source_workspace
        return scorer.score(
            changed_files=changed,
            workspace=scoring_ws,
            lines_added=added,
            lines_removed=removed,
        )
    except Exception as exc:  # noqa: BLE001 — scoring is best-effort
        logger.warning("arena_scoring_failed", error=str(exc))
        return None
    finally:
        if patched_root is not None:
            import shutil
            shutil.rmtree(patched_root.parent, ignore_errors=True)


def _extract_changed_files(diff_text: str) -> list[str]:
    out: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            if path.startswith("b/"):
                path = path[2:]
            if path != "/dev/null" and path and path not in out:
                out.append(path)
    return out


def _count_lines(diff_text: str) -> tuple[int, int]:
    added = removed = 0
    for line in diff_text.splitlines():
        # Skip the file-level +++ / --- headers.
        if line.startswith("+++ ") or line.startswith("--- "):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return added, removed


