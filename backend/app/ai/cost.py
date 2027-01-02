"""Per-tenant AI cost accounting + budget check.

Two entry points, both accept a ``Session`` so they play nicely with
the existing request-scoped DB DI:

- ``record(session, tenant_id, feature, cost)`` — persist the
  ``CostRecord`` the AIAdapter emitted. Idempotent at the row level
  (no dedup key; the caller decides whether to replay).
- ``check_daily_budget(session, tenant_id)`` — returns a ``BudgetStatus``
  with ``(allowed, used_usd_24h, limit_usd)``. Safe to call before
  the AI request; the router enforces the verdict.

Both are small and deliberately not wrapped in their own service
class — over-engineering a cost accountant isn't the point. The
enforcement contract lives in the router.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import CostRecord
from app.config import get_settings
from app.models.ai_cost import AICostRecord


@dataclass(frozen=True)
class BudgetStatus:
    """Result of check_daily_budget. `limit_usd` is None when no
    budget is configured (the v0.2 back-compat default)."""

    allowed: bool
    used_usd_24h: Decimal
    limit_usd: float | None

    @property
    def reason(self) -> str | None:
        """Human-readable reason for a deny. Empty when allowed."""
        if self.allowed:
            return None
        return (
            f"tenant has spent ${self.used_usd_24h} on AI in the last 24h, "
            f"which meets or exceeds the daily budget of "
            f"${self.limit_usd}. Retry after the clock rolls forward or "
            f"ask an operator to raise AI_DAILY_USD_BUDGET."
        )


def record(
    session: Session,
    *,
    tenant_id: UUID,
    feature: str,
    cost: CostRecord,
) -> AICostRecord:
    """Persist the CostRecord against a tenant. Commits the current
    session. The caller owns the session lifecycle otherwise."""
    usd: Decimal | None = None
    if cost.usd_cost is not None:
        # Provider surfaced a dollar figure — store as Decimal to avoid
        # float drift. NEVER guess from token counts (adapter contract).
        usd = Decimal(str(cost.usd_cost))
    row = AICostRecord(
        tenant_id=tenant_id,
        feature=feature,
        provider=cost.provider,
        model=cost.model,
        input_tokens=cost.input_tokens,
        output_tokens=cost.output_tokens,
        usd_cost=usd,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def check_daily_budget(
    session: Session, *, tenant_id: UUID,
) -> BudgetStatus:
    """Sum usd_cost for this tenant over the trailing 24h and
    compare to the configured ceiling.

    - No ceiling configured (settings.ai_daily_usd_budget is None)
      → always allowed. v0.2 back-compat default.
    - Ceiling configured + used >= ceiling → deny.
    - Ceiling configured + used < ceiling → allow.

    Rows with NULL usd_cost do not count against the budget — the
    provider didn't surface a cost; we refuse to guess. Operators
    who need a token-based cap can add one in a later ADR.
    """
    limit = get_settings().ai_daily_usd_budget

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    total: Decimal | None = session.execute(
        select(func.coalesce(func.sum(AICostRecord.usd_cost), Decimal("0")))
        .where(AICostRecord.tenant_id == tenant_id)
        .where(AICostRecord.created_at >= cutoff)
        .where(AICostRecord.usd_cost.is_not(None))
    ).scalar_one()
    used = total or Decimal("0")

    if limit is None:
        return BudgetStatus(allowed=True, used_usd_24h=used, limit_usd=None)

    allowed = used < Decimal(str(limit))
    return BudgetStatus(allowed=allowed, used_usd_24h=used, limit_usd=limit)
