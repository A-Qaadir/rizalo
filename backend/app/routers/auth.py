"""Token management routes.

Scoped to the caller's tenant — a principal can only mint, list or
revoke tokens for their own tenant. Cross-tenant attempts are 404
(route scope: `/tenants/{tenant_id}/tokens`).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.tokens import TokenService
from app.db import get_session
from app.schemas.api_token import (
    ApiTokenCreateIn,
    ApiTokenListOut,
    ApiTokenMintedOut,
    ApiTokenOut,
)
from app.tenancy import Principal, get_principal

router = APIRouter(tags=["auth"])


def _require_own_tenant(principal: Principal, tenant_id: UUID) -> None:
    if principal.tenant_id != tenant_id:
        # 404 (not 403) to avoid leaking tenant existence to a token
        # that doesn't belong to it — same convention every other
        # tenant-scoped surface uses.
        raise HTTPException(status_code=404, detail="tenant not found")


def _to_out(row) -> ApiTokenOut:
    return ApiTokenOut(
        id=row.id,
        name=row.name,
        created_at=row.created_at,
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
    )


@router.post(
    "/tenants/{tenant_id}/tokens",
    response_model=ApiTokenMintedOut,
    status_code=status.HTTP_201_CREATED,
)
def mint_token(
    tenant_id: UUID,
    payload: ApiTokenCreateIn,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> ApiTokenMintedOut:
    from app.models.api_token import ApiToken

    _require_own_tenant(principal, tenant_id)
    try:
        minted = TokenService(session).mint(
            tenant_id=tenant_id, name=payload.name, ttl_days=payload.ttl_days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    row = session.get(ApiToken, minted.id)
    return ApiTokenMintedOut(
        id=minted.id,
        name=minted.name,
        created_at=row.created_at,
        expires_at=minted.expires_at,
        raw_token=minted.raw_token,
    )


@router.get(
    "/tenants/{tenant_id}/tokens",
    response_model=ApiTokenListOut,
)
def list_tokens(
    tenant_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> ApiTokenListOut:
    _require_own_tenant(principal, tenant_id)
    rows = TokenService(session).list_for_tenant(tenant_id)
    return ApiTokenListOut(tokens=[_to_out(r) for r in rows])


@router.delete(
    "/tenants/{tenant_id}/tokens/{token_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_token(
    tenant_id: UUID,
    token_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> None:
    _require_own_tenant(principal, tenant_id)
    if not TokenService(session).revoke(tenant_id=tenant_id, token_id=token_id):
        raise HTTPException(status_code=404, detail="token not found")
    return None
