"""Tenant-scoped repository routes.

Every read and write is bounded by the Principal's tenant_id — a
caller cannot name another tenant's repository, even by its UUID.
Cross-tenant access returns 404 (docs/api/conventions.md: never 403).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.repositories.service import (
    CloneError,
    RepositoryError,
    RepositoryService,
)
from app.repositories.storage import RepositoryStorage
from app.schemas.repository import (
    CloneRequest,
    RepositoryCreate,
    RepositoryOut,
    RevisionOut,
    TreeOut,
)
from app.tenancy import Principal, get_principal

router = APIRouter(prefix="/repositories", tags=["repositories"])


def _service(session: Session) -> RepositoryService:
    return RepositoryService(
        session=session,
        storage=RepositoryStorage(get_settings().repo_storage_dir),
    )


@router.post("", response_model=RepositoryOut, status_code=status.HTTP_201_CREATED)
def register(
    payload: RepositoryCreate,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> RepositoryOut:
    svc = _service(session)
    try:
        repo = svc.register(
            tenant_id=principal.tenant_id,
            slug=payload.slug,
            display_name=payload.display_name,
            url=payload.url,
        )
    except RepositoryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RepositoryOut.model_validate(repo)


@router.get("", response_model=list[RepositoryOut])
def list_repositories(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> list[RepositoryOut]:
    svc = _service(session)
    return [RepositoryOut.model_validate(r) for r in svc.list_for_tenant(principal.tenant_id)]


@router.post(
    "/{repository_id}/clone",
    response_model=RevisionOut,
    status_code=status.HTTP_201_CREATED,
)
def clone(
    repository_id: UUID,
    payload: CloneRequest,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> RevisionOut:
    svc = _service(session)
    repo = svc.get_for_tenant(principal.tenant_id, repository_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found.")
    try:
        result = svc.clone_latest(repo, branch=payload.branch)
    except CloneError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return RevisionOut(
        id=result.revision_id,
        commit_sha=result.commit_sha,
        branch=result.branch,
        fetched_at=repo.created_at,
    )


@router.get("/{repository_id}/tree", response_model=TreeOut)
def tree(
    repository_id: UUID,
    commit_sha: str | None = None,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> TreeOut:
    svc = _service(session)
    repo = svc.get_for_tenant(principal.tenant_id, repository_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found.")
    revisions = sorted(repo.revisions, key=lambda r: r.fetched_at, reverse=True)
    if commit_sha:
        revision = next((r for r in revisions if r.commit_sha.startswith(commit_sha)), None)
    else:
        revision = revisions[0] if revisions else None
    if revision is None:
        raise HTTPException(status_code=404, detail="Revision not found.")
    max_entries = 500
    entries = svc.list_tree(repo, revision, max_entries=max_entries)
    return TreeOut(
        commit_sha=revision.commit_sha,
        entries=entries,
        truncated=len(entries) >= max_entries,
    )
