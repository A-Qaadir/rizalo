"""BYOK + budget routes, all scoped to /tenants/me.

`me` resolves to `principal.tenant_id` so a caller can never see or
mutate another tenant's AI settings — the same cross-tenant 404
convention every other surface uses.
"""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.ai import budget as budget_mod
from app.ai import credentials as creds
from app.config import get_settings
from app.db import get_session
from app.schemas.ai_settings import (
    AIBudgetOut,
    AIBudgetSetIn,
    AICredentialListOut,
    AICredentialOut,
    AICredentialSetIn,
)
from app.tenancy import Principal, get_principal

router = APIRouter(tags=["ai-settings"])


def _summary_to_out(s: creds.CredentialSummary) -> AICredentialOut:
    return AICredentialOut(
        id=s.id,
        provider=s.provider,
        label=s.label,
        key_fingerprint=s.key_fingerprint,
        created_at=s.created_at,
        last_used_at=s.last_used_at,
    )


# ---- credentials --------------------------------------------------


@router.put(
    "/tenants/me/ai-credentials",
    response_model=AICredentialOut,
    status_code=status.HTTP_200_OK,
)
def set_or_rotate_credential(
    payload: AICredentialSetIn,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> AICredentialOut:
    try:
        summary = creds.set_or_rotate(
            session,
            tenant_id=principal.tenant_id,
            provider=payload.provider,
            plaintext_key=payload.plaintext_key,
            label=payload.label,
        )
    except creds.BYOKNotAvailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except creds.BYOKInvalidKey as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _summary_to_out(summary)


@router.get(
    "/tenants/me/ai-credentials",
    response_model=AICredentialListOut,
)
def list_credentials(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> AICredentialListOut:
    rows = creds.list_for_tenant(session, tenant_id=principal.tenant_id)
    return AICredentialListOut(credentials=[_summary_to_out(r) for r in rows])


@router.delete(
    "/tenants/me/ai-credentials/{credential_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_credential(
    credential_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> None:
    ok = creds.delete(
        session, tenant_id=principal.tenant_id, credential_id=credential_id
    )
    if not ok:
        raise HTTPException(status_code=404, detail="credential not found")
    return None


# ---- budget -------------------------------------------------------


@router.get(
    "/tenants/me/ai-budget",
    response_model=AIBudgetOut,
)
def get_budget(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> AIBudgetOut:
    status = budget_mod.check_daily(session, tenant_id=principal.tenant_id)
    settings = get_settings()
    return AIBudgetOut(
        daily_usd=status.limit_usd,
        used_usd_24h=status.used_usd_24h,
        max_daily_usd=Decimal(str(settings.ai_max_daily_usd_budget)),
        default_daily_usd=Decimal(str(settings.ai_default_daily_usd_budget)),
    )


@router.put(
    "/tenants/me/ai-budget",
    response_model=AIBudgetOut,
)
def set_budget(
    payload: AIBudgetSetIn,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> AIBudgetOut:
    # Writes the clamped value. If the caller asked for > max, they
    # get the max back — surfaced in the response so the UI can say
    # "we set it to the platform max of $50/day".
    budget_mod.set_budget(
        session, tenant_id=principal.tenant_id, daily_usd=payload.daily_usd,
    )
    # Re-query via check_daily so the response also has used_usd_24h.
    status = budget_mod.check_daily(session, tenant_id=principal.tenant_id)
    settings = get_settings()
    return AIBudgetOut(
        daily_usd=status.limit_usd,
        used_usd_24h=status.used_usd_24h,
        max_daily_usd=Decimal(str(settings.ai_max_daily_usd_budget)),
        default_daily_usd=Decimal(str(settings.ai_default_daily_usd_budget)),
    )
