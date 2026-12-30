"""Runtime intel routes.

Three endpoints:

- POST /repositories/{id}/ingest-keys    (tenant-authed, mints key)
- GET  /repositories/{id}/ingest-keys    (tenant-authed, lists keys)
- GET  /repositories/{id}/spans          (tenant-authed, lists spans)
- POST /v1/traces                        (OTLP-authed, accepts OTLP/JSON)

The OTLP endpoint authenticates on the ``Authorization: Bearer <key>``
header instead of a tenant Principal — it is designed to be called by a
running application's OTel exporter, not a human in a browser. The key
resolves to exactly one repository, so a leaked key cannot reach another
repo or tenant.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models.repository import Repository
from app.models.runtime import RuntimeIngestKey, RuntimeSpan
from app.runtime.otlp import OtlpParseError, parse_otlp_traces
from app.runtime.service import IngestKeyService, SpanIngestService
from app.schemas.runtime import (
    IngestKeyCreate,
    IngestKeyMinted,
    IngestKeyOut,
    OtlpIngestResponse,
    RuntimeSpanOut,
)
from app.tenancy import Principal, get_principal

router = APIRouter(tags=["runtime"])

# 4 MB is the OTLP spec's suggested default payload limit.
_MAX_OTLP_BYTES = 4 * 1024 * 1024


@router.post(
    "/repositories/{repository_id}/ingest-keys",
    response_model=IngestKeyMinted,
    status_code=status.HTTP_201_CREATED,
)
def mint_key(
    repository_id: UUID,
    payload: IngestKeyCreate,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> IngestKeyMinted:
    repo = _get_repo_or_404(session, repository_id, principal.tenant_id)
    minted = IngestKeyService(session).mint(
        tenant_id=principal.tenant_id,
        repository_id=repo.id,
        label=payload.label,
    )
    row = session.get(RuntimeIngestKey, minted.id)
    assert row is not None
    return IngestKeyMinted(
        id=row.id,
        label=row.label,
        key_prefix=row.key_prefix,
        revoked_at=row.revoked_at,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        raw_key=minted.raw,  # shown ONCE
    )


@router.get(
    "/repositories/{repository_id}/ingest-keys",
    response_model=list[IngestKeyOut],
)
def list_keys(
    repository_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> list[IngestKeyOut]:
    repo = _get_repo_or_404(session, repository_id, principal.tenant_id)
    rows = (
        session.execute(
            select(RuntimeIngestKey)
            .where(
                RuntimeIngestKey.tenant_id == principal.tenant_id,
                RuntimeIngestKey.repository_id == repo.id,
            )
            .order_by(RuntimeIngestKey.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        IngestKeyOut(
            id=r.id,
            label=r.label,
            key_prefix=r.key_prefix,
            revoked_at=r.revoked_at,
            created_at=r.created_at,
            last_used_at=r.last_used_at,
        )
        for r in rows
    ]


@router.get(
    "/repositories/{repository_id}/spans",
    response_model=list[RuntimeSpanOut],
)
def list_spans(
    repository_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    limit: int = 100,
) -> list[RuntimeSpanOut]:
    repo = _get_repo_or_404(session, repository_id, principal.tenant_id)
    rows = (
        session.execute(
            select(RuntimeSpan)
            .where(
                RuntimeSpan.tenant_id == principal.tenant_id,
                RuntimeSpan.repository_id == repo.id,
            )
            .order_by(RuntimeSpan.received_at.desc())
            .limit(min(max(limit, 1), 500))
        )
        .scalars()
        .all()
    )
    return [
        RuntimeSpanOut(
            id=r.id,
            trace_id=r.trace_id,
            span_id=r.span_id,
            parent_span_id=r.parent_span_id,
            name=r.name,
            kind=r.kind,
            status_code=r.status_code,
            status_message=r.status_message,
            start_unix_nano=r.start_unix_nano,
            end_unix_nano=r.end_unix_nano,
            service_name=r.service_name,
            attributes=r.attributes,
            received_at=r.received_at,
        )
        for r in rows
    ]


@router.post("/v1/traces", response_model=OtlpIngestResponse)
async def ingest_otlp_traces(
    request: Request,
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> OtlpIngestResponse:
    raw_key = _extract_bearer(authorization)
    if raw_key is None:
        raise HTTPException(status_code=401, detail="missing bearer token")

    keys = IngestKeyService(session)
    key = keys.resolve(raw_key)
    if key is None:
        # Deliberately generic — we don't tell the caller whether the key
        # was unknown, revoked, or for a deleted repo.
        raise HTTPException(status_code=401, detail="invalid ingest key")

    repo = session.get(Repository, key.repository_id)
    if repo is None:
        raise HTTPException(status_code=401, detail="invalid ingest key")

    # Rate limit AFTER auth so an unauth caller can't exhaust a
    # tenant's budget; keyed by the ingest key so one noisy key
    # doesn't drown out another belonging to the same tenant.
    from app.ratelimit.deps import rate_limit_by_key
    rate_limit_by_key(
        f"otlp:{key.id}",
        limit=600,  # ~10/s steady; a 1s burst to the limit is fine
        per_seconds=60,
    )

    # Reject on Content-Length first, so a hostile client can't make the
    # worker allocate 2 GB before we say 413. For chunked requests
    # (no Content-Length) stream and short-circuit as soon as the running
    # byte count passes the cap.
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > _MAX_OTLP_BYTES:
                raise HTTPException(status_code=413, detail="payload too large")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="invalid content-length") from exc
        body = await request.body()
    else:
        chunks: list[bytes] = []
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > _MAX_OTLP_BYTES:
                raise HTTPException(status_code=413, detail="payload too large")
            chunks.append(chunk)
        body = b"".join(chunks)

    import json
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"invalid json: {exc}") from exc

    try:
        spans = parse_otlp_traces(
            payload, max_spans=SpanIngestService.MAX_SPANS_PER_BATCH
        )
    except OtlpParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        count = SpanIngestService(session).ingest(
            repository=repo, spans=spans, mark_key_used=key
        )
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    from app.observability.metrics import span_ingest_rows_total
    span_ingest_rows_total.inc(count)
    return OtlpIngestResponse(accepted=count)


def _get_repo_or_404(session: Session, repo_id: UUID, tenant_id: UUID) -> Repository:
    repo = session.get(Repository, repo_id)
    if repo is None or repo.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="repository not found")
    return repo


def _extract_bearer(header: str | None) -> str | None:
    if not header:
        return None
    parts = header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None
