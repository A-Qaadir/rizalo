"""Phase 10c — AI cost accounting + budget enforcement."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.ai import CostRecord
from app.ai.cost import check_daily_budget, record as record_cost
from app.db import SessionLocal, engine
from app.main import app
from app.models.ai_cost import AICostRecord
from app.models.identity import Tenant
from app.models.repository import RepoRevision, Repository
from app.models.testing import Hypothesis, Investigation, TestResult, TestRun


# ---- fixtures ----


@pytest.fixture()
def tenant():
    t = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=t, slug=f"ac-{t.hex[:6]}", display_name="ac"))
        s.commit()
    try:
        yield t
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": t})


def _cost(usd: float | None = 0.01, tokens: int = 100) -> CostRecord:
    return CostRecord(
        provider="fake",
        model="fake-1",
        input_tokens=tokens,
        output_tokens=tokens,
        usd_cost=usd,
    )


# ---- record() ----


def test_record_persists_cost_record(tenant) -> None:
    with SessionLocal() as s:
        row = record_cost(
            s, tenant_id=tenant, feature="test_generator", cost=_cost(usd=0.0123),
        )
        assert row.id is not None
        assert row.tenant_id == tenant
        assert row.feature == "test_generator"
        assert row.input_tokens == 100
        assert row.output_tokens == 100
        assert row.usd_cost == Decimal("0.012300")


def test_record_handles_null_usd(tenant) -> None:
    """Provider didn't surface a dollar figure — we persist NULL, never
    guess from token counts (adapter contract)."""
    with SessionLocal() as s:
        row = record_cost(
            s, tenant_id=tenant, feature="investigator", cost=_cost(usd=None),
        )
        assert row.usd_cost is None


# ---- check_daily_budget ----


def test_check_returns_allowed_when_no_budget_configured(tenant, monkeypatch) -> None:
    """Back-compat default: no budget → always allowed."""
    from app.ai import cost as cost_module

    class _S:
        ai_daily_usd_budget = None

    monkeypatch.setattr(cost_module, "get_settings", lambda: _S())

    with SessionLocal() as s:
        record_cost(s, tenant_id=tenant, feature="t", cost=_cost(usd=1_000_000.0))
        status = check_daily_budget(s, tenant_id=tenant)
    assert status.allowed is True
    assert status.limit_usd is None


def test_check_denies_when_used_meets_or_exceeds_limit(tenant, monkeypatch) -> None:
    from app.ai import cost as cost_module

    class _S:
        ai_daily_usd_budget = 1.0

    monkeypatch.setattr(cost_module, "get_settings", lambda: _S())

    with SessionLocal() as s:
        record_cost(s, tenant_id=tenant, feature="t", cost=_cost(usd=0.60))
        record_cost(s, tenant_id=tenant, feature="t", cost=_cost(usd=0.50))
        status = check_daily_budget(s, tenant_id=tenant)
    assert status.allowed is False
    assert status.used_usd_24h == Decimal("1.100000")
    assert status.reason is not None
    assert "1.10" in status.reason or "1.100000" in status.reason


def test_check_allows_when_under_limit(tenant, monkeypatch) -> None:
    from app.ai import cost as cost_module

    class _S:
        ai_daily_usd_budget = 10.0

    monkeypatch.setattr(cost_module, "get_settings", lambda: _S())

    with SessionLocal() as s:
        record_cost(s, tenant_id=tenant, feature="t", cost=_cost(usd=0.50))
        status = check_daily_budget(s, tenant_id=tenant)
    assert status.allowed is True
    assert status.used_usd_24h == Decimal("0.500000")
    assert status.limit_usd == 10.0


def test_check_ignores_records_older_than_24h(tenant, monkeypatch) -> None:
    """The budget is a ROLLING 24h window, not calendar-day. A row
    from 25h ago must not count."""
    from app.ai import cost as cost_module

    class _S:
        ai_daily_usd_budget = 1.0

    monkeypatch.setattr(cost_module, "get_settings", lambda: _S())

    with SessionLocal() as s:
        row = record_cost(s, tenant_id=tenant, feature="t", cost=_cost(usd=5.0))
        # Backdate the row by 25h.
        row.created_at = datetime.now(timezone.utc) - timedelta(hours=25)
        s.commit()
        status = check_daily_budget(s, tenant_id=tenant)
    assert status.allowed is True
    assert status.used_usd_24h == Decimal("0")


def test_check_ignores_null_usd_rows(tenant, monkeypatch) -> None:
    """A row where the provider didn't surface a dollar figure does
    not count against the budget — we refuse to guess from tokens."""
    from app.ai import cost as cost_module

    class _S:
        ai_daily_usd_budget = 1.0

    monkeypatch.setattr(cost_module, "get_settings", lambda: _S())

    with SessionLocal() as s:
        for _ in range(1000):
            record_cost(s, tenant_id=tenant, feature="t", cost=_cost(usd=None))
        status = check_daily_budget(s, tenant_id=tenant)
    assert status.allowed is True
    assert status.used_usd_24h == Decimal("0")


# ---- router end-to-end ----


@pytest.fixture()
def tenant_with_investigation(tenant):
    rid = uuid4()
    with SessionLocal() as s:
        s.add(Repository(
            id=rid, tenant_id=tenant, slug=f"r-{uuid4().hex[:6]}",
            display_name="r", url="https://example.com/r.git",
            default_branch="main", status="registered",
        ))
        s.commit()
        rev = RepoRevision(
            repository_id=rid, tenant_id=tenant, commit_sha="0" * 40, branch="main",
        )
        s.add(rev); s.commit(); s.refresh(rev)
        run = TestRun(
            tenant_id=tenant, repository_id=rid, revision_id=rev.id,
            command="pytest", status="failed", duration_seconds=1.0,
            total=1, passed=0, failed=1, errored=0, skipped=0,
        )
        s.add(run); s.commit(); s.refresh(run)
        tr_row = TestResult(
            tenant_id=tenant, test_run_id=run.id,
            classname="t", name="test_x",
            file="tests/test_x.py", line=1,
            outcome="failed", duration_seconds=0.01, message="fail",
        )
        s.add(tr_row); s.commit(); s.refresh(tr_row)
        inv = Investigation(
            tenant_id=tenant, test_run_id=run.id, test_result_id=tr_row.id,
            status="ok", source="heuristic",
        )
        s.add(inv); s.commit(); s.refresh(inv)
        s.add(Hypothesis(
            tenant_id=tenant, investigation_id=inv.id,
            rank=0, summary="h", rationale="r", confidence=0.5, evidence=[],
        ))
        s.commit()
        inv_id = inv.id
    return {"tid": tenant, "inv_id": inv_id}


class _OkAdapter:
    provider = "fake"
    default_model = "fake-1"

    def __init__(self, usd: float) -> None:
        self._usd = usd

    async def complete(self, *a, **k):
        raise NotImplementedError

    async def complete_structured(self, messages, schema, **kwargs):
        from app.ai import AIResponse
        from app.testing.generate import _ProposalSchema
        parsed = _ProposalSchema(
            summary="s", rationale="r", test_name="test_x_regression",
            code="import pytest\ndef test_x_regression(): pass\n",
        )
        resp = AIResponse(
            text=parsed.model_dump_json(),
            stop_reason="end_turn",
            cost=CostRecord(
                provider="fake", model="fake-1",
                input_tokens=500, output_tokens=500, usd_cost=self._usd,
            ),
        )
        return parsed, resp


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


def test_router_persists_cost_on_successful_ai_call(
    tenant_with_investigation, monkeypatch,
) -> None:
    """AI path that succeeds must write exactly one cost row."""
    from app.ai import cost as cost_module
    from app.routers import test_proposals as tp_router

    class _S:
        ai_daily_usd_budget = None

    monkeypatch.setattr(cost_module, "get_settings", lambda: _S())
    monkeypatch.setattr(tp_router, "get_ai_adapter", lambda: _OkAdapter(usd=0.05))

    ids = tenant_with_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={"source": "ai"},
    )
    assert r.status_code == 201, r.text

    with SessionLocal() as s:
        rows = list(s.execute(
            text("SELECT feature, usd_cost FROM ai_cost_records WHERE tenant_id = :t"),
            {"t": ids["tid"]},
        ))
    assert len(rows) == 1
    assert rows[0][0] == "test_generator"
    assert rows[0][1] == Decimal("0.050000")


def test_router_returns_429_when_tenant_over_budget(
    tenant_with_investigation, monkeypatch,
) -> None:
    """A tenant over daily budget gets 429 BEFORE the AI call — zero
    additional tokens spent."""
    from app.ai import cost as cost_module
    from app.routers import test_proposals as tp_router

    class _S:
        ai_daily_usd_budget = 1.0

    monkeypatch.setattr(cost_module, "get_settings", lambda: _S())

    # The adapter MUST NOT be called — if it is, the test explodes.
    class _Exploder:
        provider = "x"; default_model = "x"
        async def complete(self, *a, **k): raise RuntimeError("must not be called")
        async def complete_structured(self, *a, **k):
            raise RuntimeError("must not be called after budget check denies")

    monkeypatch.setattr(tp_router, "get_ai_adapter", lambda: _Exploder())

    ids = tenant_with_investigation
    # Pre-fill the tenant's spend to exceed budget.
    with SessionLocal() as s:
        record_cost(s, tenant_id=ids["tid"], feature="t", cost=_cost(usd=1.5))

    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={"source": "ai"},
    )
    assert r.status_code == 429
    body = r.json()["error"]
    assert "daily budget" in body["message"].lower()
    assert r.headers.get("Retry-After") == "3600"


def test_router_heuristic_does_not_touch_cost_ledger(
    tenant_with_investigation, monkeypatch,
) -> None:
    """Heuristic path is free. A heuristic call must NOT write a
    cost row (would corrupt the budget math)."""
    ids = tenant_with_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={"source": "heuristic"},
    )
    assert r.status_code == 201

    with SessionLocal() as s:
        count = s.execute(
            text("SELECT count(*) FROM ai_cost_records WHERE tenant_id = :t"),
            {"t": ids["tid"]},
        ).scalar_one()
    assert count == 0
