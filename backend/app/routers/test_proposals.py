"""Phase 10a — test-proposal routes.

Scoped under /investigations/{investigation_id}/test-proposals because
a proposal is always in service of one investigation. Cross-tenant
access returns 404 (never 403) — the convention every tenanted
surface uses.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.ai import budget as budget_mod
from app.ai import credentials as creds_mod
from app.ai import get_ai_adapter_for_tenant
from app.db import get_session
from app.models.testing import Investigation, TestResult
from app.models.testing_ext import TestProposal
from app.ratelimit.deps import rate_limit
from app.schemas.test_proposal import (
    TestProposalCreateIn,
    TestProposalListOut,
    TestProposalOut,
)
from app.tenancy import Principal, get_principal
from app.testing.generate import AITestGenerator, HeuristicTestGenerator

router = APIRouter(tags=["test-proposals"])


def _to_out(row: TestProposal) -> TestProposalOut:
    return TestProposalOut(
        id=row.id,
        investigation_id=row.investigation_id,
        source=row.source,
        summary=row.summary,
        rationale=row.rationale,
        file_path=row.file_path,
        test_name=row.test_name,
        code=row.code,
        covers_hypothesis_ids=row.covers_hypothesis_ids or [],
        status=row.status,
        created_at=row.created_at,
    )


def _get_investigation_or_404(
    session: Session, investigation_id: UUID, tenant_id: UUID
) -> Investigation:
    inv = session.get(Investigation, investigation_id)
    if inv is None or inv.tenant_id != tenant_id:
        # 404 (not 403) — cross-tenant leak protection, see
        # backend/tests/test_cross_tenant_isolation.py.
        raise HTTPException(status_code=404, detail="investigation not found")
    return inv


@router.post(
    "/investigations/{investigation_id}/test-proposals",
    response_model=TestProposalOut,
    status_code=status.HTTP_201_CREATED,
    # Expensive: AI path costs real tokens. 30/min per tenant keeps
    # the budget sane for both heuristic and AI callers.
    dependencies=[Depends(rate_limit(limit=30, per_seconds=60))],
)
async def create_test_proposal(
    investigation_id: UUID,
    payload: TestProposalCreateIn,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> TestProposalOut:
    inv = _get_investigation_or_404(session, investigation_id, principal.tenant_id)
    tr = session.get(TestResult, inv.test_result_id)
    if tr is None:
        # Should never happen — investigations reference a real
        # TestResult via FK. But explicit is better than a 500.
        raise HTTPException(
            status_code=500, detail="investigation references a missing test result"
        )

    if payload.source == "ai":
        # Phase 10d BYOK: resolve adapter using THIS TENANT's stored key.
        # Three distinct error states so the UI can tell them apart:
        #   503 — platform BYOK not available OR tenant has no key set
        #   429 — tenant's own daily budget exhausted
        #   502 — provider returned unusable output or errored
        # The platform NEVER falls back to a shared operator key.
        try:
            adapter = get_ai_adapter_for_tenant(
                session, tenant_id=principal.tenant_id,
            )
        except creds_mod.BYOKNotAvailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if adapter is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "No AI provider key is configured for this tenant. "
                    "Add one under Settings → AI "
                    "(PUT /tenants/me/ai-credentials). Retry with "
                    "source='heuristic' to use the deterministic scaffold "
                    "instead."
                ),
            )

        # Budget check BEFORE any tokens are spent.
        status_ = budget_mod.check_daily(
            session, tenant_id=principal.tenant_id,
        )
        if not status_.allowed:
            raise HTTPException(
                status_code=429,
                detail=status_.reason,
                headers={"Retry-After": "3600"},
            )
        result = await AITestGenerator(adapter).generate(
            investigation=inv, test_result=tr,
        )
        if result is None:
            raise HTTPException(
                status_code=502,
                detail=(
                    "AI provider rejected or failed the request; nothing was "
                    "fabricated. Retry, or request source='heuristic' to get "
                    "a deterministic scaffold instead."
                ),
            )
        data, cost = result
        # Record spend AFTER we have a proposal. Failed calls do not
        # bill — the provider's own invoice is truth for failures.
        budget_mod.record_cost(
            session,
            tenant_id=principal.tenant_id,
            feature="test_generator",
            cost=cost,
        )
    else:
        # Default / explicit "heuristic"
        data = HeuristicTestGenerator().generate(
            investigation=inv, test_result=tr,
        )

    row = TestProposal(
        tenant_id=principal.tenant_id,
        investigation_id=inv.id,
        source=data.source,
        summary=data.summary,
        rationale=data.rationale,
        file_path=data.file_path,
        test_name=data.test_name,
        code=data.code,
        covers_hypothesis_ids=data.covers_hypothesis_ids,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _to_out(row)


@router.get(
    "/investigations/{investigation_id}/test-proposals",
    response_model=TestProposalListOut,
)
def list_test_proposals(
    investigation_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> TestProposalListOut:
    _get_investigation_or_404(session, investigation_id, principal.tenant_id)
    rows = list(
        session.execute(
            select(TestProposal)
            .where(TestProposal.investigation_id == investigation_id)
            .order_by(desc(TestProposal.created_at))
        ).scalars()
    )
    return TestProposalListOut(proposals=[_to_out(r) for r in rows])
