"""Per-tenant AI cost accounting + daily budget.

Contract:

  - Budget is ROLLING 24h, not calendar-day. A row from 25h ago does
    not contribute. Operators reason about "last day", not "today".
  - Rows with NULL usd_cost do NOT count. Provider didn't surface a
    $ figure; we NEVER guess from token counts. An operator who wants
    token caps can add one in a later ADR.
  - A tenant with no TenantAIBudget row yet gets the platform default
    (settings.ai_default_daily_usd_budget) applied implicitly. The
    row is created lazily on the first write (set_budget()), never
    on a read — a read must be side-effect-free.
  - set_budget() CLAMPS to [0, settings.ai_max_daily_usd_budget]. A
    compromised session that POSTs daily_usd=1_000_000 gets
    daily_usd=max silently — we prefer a safe ceiling to a 400.
  - Budget is enforced in the router BEFORE the AI call, never after.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import CostRecord
from app.config import get_settings
from app.models.ai_byok import AICostRecord, TenantAIBudget


@dataclass(frozen=True)
class BudgetStatus:
    allowed: bool
    used_usd_24h: Decimal
    limit_usd: Decimal

    @property
    def reason(self) -> str | None:
        if self.allowed:
            return None
        return (
            f"tenant has spent ${self.used_usd_24h} on AI in the last 24h, "
            f"which meets or exceeds the daily budget of ${self.limit_usd}. "
            f"Retry after the rolling-24h window clears, or raise your "
            f"daily budget (up to the platform max) under Settings."
        )


def _clamp_budget(requested: Decimal) -> Decimal:
    """Clamp to [0, platform max]. Deliberate: we prefer a SAFE
    silent clamp to a 400, because a 400 under a compromised session
    might be retried in a loop."""
    hard_max = Decimal(str(get_settings().ai_max_daily_usd_budget))
    if requested < 0:
        return Decimal("0")
    if requested > hard_max:
        return hard_max
    return requested


def get_effective_budget(session: Session, *, tenant_id: UUID) -> Decimal:
    """Read-only. Returns the tenant's daily_usd if they have a row,
    else the platform default. NEVER creates a row (that's for
    set_budget)."""
    row = session.get(TenantAIBudget, tenant_id)
    if row is not None:
        return row.daily_usd
    return Decimal(str(get_settings().ai_default_daily_usd_budget))


def set_budget(
    session: Session, *, tenant_id: UUID, daily_usd: Decimal,
) -> Decimal:
    """Create or update the tenant's TenantAIBudget row. Returns the
    value actually stored AFTER clamping — the caller should surface
    this so a user who asked for $1M sees they got the platform max."""
    clamped = _clamp_budget(daily_usd)
    row = session.get(TenantAIBudget, tenant_id)
    if row is None:
        row = TenantAIBudget(tenant_id=tenant_id, daily_usd=clamped)
        session.add(row)
    else:
        row.daily_usd = clamped
        row.updated_at = datetime.now(UTC)
    session.commit()
    session.refresh(row)
    return row.daily_usd


def check_daily(session: Session, *, tenant_id: UUID) -> BudgetStatus:
    """Sum usd_cost in trailing 24h; compare to the tenant's
    effective budget."""
    limit = get_effective_budget(session, tenant_id=tenant_id)
    cutoff = datetime.now(UTC) - timedelta(hours=24)
    total: Decimal | None = session.execute(
        select(func.coalesce(func.sum(AICostRecord.usd_cost), Decimal("0")))
        .where(AICostRecord.tenant_id == tenant_id)
        .where(AICostRecord.created_at >= cutoff)
        .where(AICostRecord.usd_cost.is_not(None))
    ).scalar_one()
    used = total or Decimal("0")
    return BudgetStatus(allowed=used < limit, used_usd_24h=used, limit_usd=limit)


def record_cost(
    session: Session, *, tenant_id: UUID, feature: str, cost: CostRecord,
) -> AICostRecord:
    usd: Decimal | None = None
    if cost.usd_cost is not None:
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
