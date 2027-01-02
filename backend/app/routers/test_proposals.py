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

from app.ai import get_ai_adapter
from app.ai.cost import check_daily_budget
from app.ai.cost import record as record_ai_cost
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
        adapter = get_ai_adapter()
        if adapter is None:
            # Fail loud, never silently downgrade — the caller asked
            # for AI; if we returned a heuristic under the label
            # "heuristic" they'd have to inspect the row to notice.
            raise HTTPException(
                status_code=503,
                detail=(
                    "AI provider is not configured (ANTHROPIC_API_KEY unset). "
                    "Retry with source='heuristic' for the deterministic path, "
                    "or configure the provider before requesting source='ai'."
                ),
            )
        # Phase 10c: per-tenant daily AI cost ceiling. Check BEFORE
        # the call — a tenant that's over budget must not incur even
        # one more token of spend. Returns 429 with Retry-After hint
        # (next 24h rollover, so we don't fabricate an exact wait).
        budget = check_daily_budget(session, tenant_id=principal.tenant_id)
        if not budget.allowed:
            raise HTTPException(
                status_code=429,
                detail=budget.reason,
                headers={"Retry-After": "3600"},
            )
        result = await AITestGenerator(adapter).generate(
            investigation=inv, test_result=tr
        )
        if result is None:
            # Adapter threw (network, parse failure, rate limit). The
            # log line in AITestGenerator.generate() named the cause;
            # surface to the caller as 502 so the client can retry or
            # explicitly fall back to heuristic.
            raise HTTPException(
                status_code=502,
                detail=(
                    "AI provider rejected or failed the request; nothing was "
                    "fabricated. Retry, or request source='heuristic' to get "
                    "a deterministic scaffold instead."
                ),
            )
        data, cost = result
        # Record the spend AFTER we have a proposal to hand back.
        # A failed call (returned None above) is not billed — the
        # provider's own invoice is the source of truth for failures.
        record_ai_cost(
            session,
            tenant_id=principal.tenant_id,
            feature="test_generator",
            cost=cost,
        )
    else:
        # Default / explicit "heuristic"
        data = HeuristicTestGenerator().generate(
            investigation=inv, test_result=tr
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
