"""Project Brain routes (Phase 11b).

  POST /repositories/{repo_id}/revisions/{sha}/brain/scan
        Idempotent. Clones the revision, extracts symbols, persists.
        Returns the BrainScan row regardless of outcome (status may be
        "ok" | "error" | "timeout" | "too_large").

  GET  /repositories/{repo_id}/brain/scans/latest
        Latest scan for this repo (any revision). Used by the project
        detail card.

  GET  /repositories/{repo_id}/brain/scans/{scan_id}/symbols
        Paginated symbol list for a scan. Defaults limit=100, max 1000.

All cross-tenant accesses return 404 (never 403), per the convention.
"""

from __future__ import annotations

import logging
from collections import Counter
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.brain.service import scan_revision
from app.db import get_session
from app.models.brain import BrainScan, CodeSymbol
from app.models.repository import RepoRevision, Repository
from app.ratelimit.deps import rate_limit
from app.schemas.brain import (
    BrainScanOut,
    BrainScanSummaryOut,
    CodeSymbolListOut,
    CodeSymbolOut,
)
from app.tenancy import Principal, get_principal

logger = logging.getLogger(__name__)
router = APIRouter(tags=["brain"])


def _scan_out(s: BrainScan) -> BrainScanOut:
    return BrainScanOut(
        id=s.id,
        repository_id=s.repository_id,
        revision_id=s.revision_id,
        status=s.status,
        symbol_count=s.symbol_count,
        error=s.error,
        languages=s.languages or [],
        created_at=s.created_at,
        finished_at=s.finished_at,
    )


def _sym_out(s: CodeSymbol) -> CodeSymbolOut:
    return CodeSymbolOut(
        id=s.id,
        scan_id=s.scan_id,
        language=s.language,
        kind=s.kind,
        qualified_name=s.qualified_name,
        file_path=s.file_path,
        line_start=s.line_start,
        line_end=s.line_end,
        docstring_summary=s.docstring_summary,
    )


def _get_repo_or_404(
    session: Session, repo_id: UUID, tenant_id: UUID,
) -> Repository:
    repo = session.get(Repository, repo_id)
    if repo is None or repo.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="repository not found")
    return repo


@router.post(
    "/repositories/{repo_id}/revisions/{sha}/brain/scan",
    response_model=BrainScanOut,
    # Clone + extract is expensive. 5/min per tenant is generous for
    # interactive use and protects the disk + bandwidth from a stuck
    # client retrying in a loop.
    dependencies=[Depends(rate_limit(limit=5, per_seconds=60))],
)
def scan_revision_route(
    repo_id: UUID,
    sha: str,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> BrainScanOut:
    repo = _get_repo_or_404(session, repo_id, principal.tenant_id)

    # Look up the revision by its commit_sha. If it doesn't exist
    # yet for this repo, create one (the clone will resolve HEAD).
    revision = session.execute(
        select(RepoRevision)
        .where(RepoRevision.repository_id == repo_id)
        .where(RepoRevision.commit_sha == sha)
    ).scalar_one_or_none()
    if revision is None:
        revision = RepoRevision(
            repository_id=repo_id,
            tenant_id=principal.tenant_id,
            commit_sha=sha,
            branch=repo.default_branch or "main",
        )
        session.add(revision)
        session.commit()
        session.refresh(revision)

    scan = scan_revision(
        session,
        tenant_id=principal.tenant_id,
        repository=repo,
        revision=revision,
    )
    return _scan_out(scan)


@router.get(
    "/repositories/{repo_id}/brain/scans/latest",
    response_model=BrainScanSummaryOut | None,
)
def latest_scan(
    repo_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> BrainScanSummaryOut | None:
    _get_repo_or_404(session, repo_id, principal.tenant_id)
    scan = session.execute(
        select(BrainScan)
        .where(BrainScan.repository_id == repo_id)
        .order_by(desc(BrainScan.created_at))
        .limit(1)
    ).scalar_one_or_none()
    if scan is None:
        return None

    # select(CodeSymbol.kind).scalars() yields the raw strings — no
    # row wrapper — so Counter() sums them directly.
    counts = Counter(
        session.execute(
            select(CodeSymbol.kind).where(CodeSymbol.scan_id == scan.id)
        ).scalars()
    )
    return BrainScanSummaryOut(
        scan=_scan_out(scan),
        counts_by_kind=dict(counts),
    )


@router.get(
    "/repositories/{repo_id}/brain/scans/{scan_id}/symbols",
    response_model=CodeSymbolListOut,
)
def list_symbols(
    repo_id: UUID,
    scan_id: UUID,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    kind: str | None = Query(default=None, max_length=32),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> CodeSymbolListOut:
    _get_repo_or_404(session, repo_id, principal.tenant_id)
    scan = session.get(BrainScan, scan_id)
    if scan is None or scan.repository_id != repo_id or scan.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="scan not found")

    stmt = select(CodeSymbol).where(CodeSymbol.scan_id == scan_id)
    if kind is not None:
        stmt = stmt.where(CodeSymbol.kind == kind)
    stmt = (
        stmt.order_by(CodeSymbol.file_path, CodeSymbol.line_start)
        .limit(limit)
        .offset(offset)
    )
    rows = list(session.execute(stmt).scalars())
    return CodeSymbolListOut(
        symbols=[_sym_out(r) for r in rows],
        scan=_scan_out(scan),
    )
