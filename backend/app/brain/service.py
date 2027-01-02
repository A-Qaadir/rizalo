"""Project Brain scan orchestrator.

One public function:

    scan_revision(session, *, tenant_id, repository, revision)
        → BrainScan (committed, with symbol rows attached)

Idempotency: if a BrainScan already exists for this (repo, revision),
it's returned unchanged. This means a UI "Scan" button is safe to
double-click, and a caller that can't tell whether a scan ran can
call us again.

Failure classes are surfaced on the returned row:
    status="ok"          — scan complete
    status="error"       — git clone or extractor raised
    status="too_large"   — workspace exceeded the size cap
    status="timeout"     — git clone walltime exceeded

The scan row is committed in ALL cases — the operational record
is always there, which the UI surfaces so the user knows what
happened rather than retrying blindly.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.brain.clone import (
    CloneError,
    CloneFailed,
    CloneTimeout,
    CloneTooLarge,
    URLRejected,
    cloned_workspace,
)
from app.brain.extract_python import extract_python
from app.brain.extract_typescript import extract_typescript
from app.config import get_settings
from app.models.brain import BrainScan, CodeSymbol
from app.models.repository import RepoRevision, Repository

logger = logging.getLogger(__name__)


def scan_revision(
    session: Session,
    *,
    tenant_id: UUID,
    repository: Repository,
    revision: RepoRevision,
) -> BrainScan:
    """Idempotent scan. Persists and commits; returns the row."""
    existing = session.execute(
        select(BrainScan)
        .where(BrainScan.repository_id == repository.id)
        .where(BrainScan.revision_id == revision.id)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    scan = BrainScan(
        tenant_id=tenant_id,
        repository_id=repository.id,
        revision_id=revision.id,
        status="running",
        symbol_count=0,
        languages=["python", "typescript"],
    )
    session.add(scan)
    session.commit()
    session.refresh(scan)

    settings = get_settings()
    parent = Path(settings.repo_storage_dir).expanduser().resolve()

    try:
        with cloned_workspace(
            url=repository.url,
            branch=revision.branch,
            commit_sha=revision.commit_sha,
            parent_dir=parent,
        ) as ws:
            # Extract Python + TypeScript in one pass. Either can
            # yield zero rows (repo has no code in that language);
            # we persist everything we find.
            all_symbols = []
            all_symbols.extend(extract_python(ws.path))
            all_symbols.extend(extract_typescript(ws.path))

            for sym in all_symbols:
                session.add(CodeSymbol(
                    tenant_id=tenant_id,
                    scan_id=scan.id,
                    repository_id=repository.id,
                    language=sym.language,
                    kind=sym.kind,
                    qualified_name=sym.qualified_name,
                    file_path=sym.file_path,
                    line_start=sym.line_start,
                    line_end=sym.line_end,
                    docstring_summary=sym.docstring_summary,
                ))
            scan.symbol_count = len(all_symbols)
            scan.status = "ok"
            scan.finished_at = datetime.now(UTC)
            session.commit()
            session.refresh(scan)
            logger.info(
                "brain_scan_ok",
                extra={
                    "repository_id": str(repository.id),
                    "revision_sha": revision.commit_sha,
                    "symbol_count": len(all_symbols),
                },
            )
            return scan
    except URLRejected as exc:
        return _mark_error(session, scan, "error", str(exc))
    except CloneTimeout as exc:
        return _mark_error(session, scan, "timeout", str(exc))
    except CloneTooLarge as exc:
        return _mark_error(session, scan, "too_large", str(exc))
    except CloneFailed as exc:
        return _mark_error(session, scan, "error", str(exc))
    except CloneError as exc:
        return _mark_error(session, scan, "error", str(exc))
    except Exception as exc:  # noqa: BLE001 — surface any leak as error
        logger.exception("brain_scan_unexpected")
        return _mark_error(
            session, scan, "error",
            f"unexpected {type(exc).__name__}: see server logs",
        )


def _mark_error(
    session: Session, scan: BrainScan, status: str, message: str,
) -> BrainScan:
    scan.status = status
    scan.error = message[:2000]
    scan.finished_at = datetime.now(UTC)
    session.commit()
    session.refresh(scan)
    return scan
