"""Memory retrieval routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.memory.retrieve import MemoryRetriever
from app.models.repository import Repository
from app.schemas.memory import MemoryEntryOut, MemorySearchOut
from app.tenancy import Principal, get_principal

router = APIRouter(tags=["memory"])


@router.get(
    "/repositories/{repository_id}/memory",
    response_model=MemorySearchOut,
)
def search_memory(
    repository_id: UUID,
    q: str | None = Query(default=None, max_length=512),
    kind: str | None = Query(default=None, max_length=32),
    verdict: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=25, ge=1, le=100),
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> MemorySearchOut:
    repo = session.get(Repository, repository_id)
    if repo is None or repo.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="repository not found")

    results = MemoryRetriever(session).search(
        tenant_id=principal.tenant_id,
        repository_id=repo.id,
        query=q,
        kind=kind,
        verdict=verdict,
        limit=limit,
    )
    return MemorySearchOut(
        query=q,
        kind=kind,
        verdict=verdict,
        hits=[
            MemoryEntryOut(
                id=r.entry.id,
                kind=r.entry.kind,
                title=r.entry.title,
                body=r.entry.body,
                payload=r.entry.payload,
                created_at=r.entry.created_at,
                rank=r.rank,
            )
            for r in results
        ],
    )
