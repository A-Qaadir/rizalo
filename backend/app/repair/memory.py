"""Memory writer — persist a complete, self-describing record of what
happened so later sessions (and later tooling) can refer back to it.

Phase 5 keeps this plain: a row with a readable title, a short markdown
body, and a JSONB payload carrying every id in the chain (investigation,
repair, before/after test runs, verdict). Phase 6 adds FTS; the pgvector
decision stays gated on ADR-0004.
"""

from __future__ import annotations

from uuid import UUID

import structlog
from sqlalchemy.orm import Session

from app.models.repair import MemoryEntry, RepairCandidate, VerificationRun
from app.models.repository import Repository

logger = structlog.get_logger(__name__)


def record_repair_outcome(
    session: Session,
    *,
    repository: Repository,
    repair: RepairCandidate,
    verification: VerificationRun,
) -> UUID:
    title = (
        f"{repair.source} repair · {verification.verdict} "
        f"· {repair.summary[:120]}"
    )
    body_lines = [
        f"# Repair outcome: {verification.verdict}",
        "",
        f"**Repair source:** {repair.source}",
        f"**Summary:** {repair.summary}",
        "",
        "## Rationale",
        repair.rationale,
        "",
        "## Verification",
        verification.notes or "(no notes)",
    ]
    payload = {
        "investigation_id": str(repair.investigation_id),
        "repair_candidate_id": str(repair.id),
        "verification_run_id": str(verification.id),
        "test_run_before_id": str(verification.test_run_before_id)
        if verification.test_run_before_id
        else None,
        "test_run_after_id": str(verification.test_run_after_id)
        if verification.test_run_after_id
        else None,
        "verdict": verification.verdict,
        "repair_source": repair.source,
    }
    entry = MemoryEntry(
        tenant_id=repair.tenant_id,
        repository_id=repository.id,
        kind="repair_outcome",
        title=title,
        body="\n".join(body_lines),
        payload=payload,
    )
    session.add(entry)
    session.commit()
    logger.info(
        "memory_recorded",
        entry_id=str(entry.id),
        verdict=verification.verdict,
    )
    return entry.id
