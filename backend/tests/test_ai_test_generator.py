"""Phase 10b — AITestGenerator + router AI path.

Covers:
  - happy path: adapter returns well-formed structured output → TestProposalData
  - adapter throws → generator returns None (never fabricates)
  - no evidence / empty workspace → still asks the model, no source slice
  - router: source='ai' with no adapter configured → 503
  - router: source='ai' with adapter that fails → 502 (NOT a silent heuristic downgrade)
  - router: source='ai' with a working fake adapter → 201 with source='ai'

The adapter fakes in this file are tiny and only implement
complete_structured — the one method the generator actually calls.
That keeps the test independent of every other AIAdapter surface.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.ai import AIAdapterError, AIResponse, CostRecord, Message, StructuredOutputError
from app.db import SessionLocal, engine
from app.main import app
from app.models.identity import Tenant
from app.models.repository import RepoRevision, Repository
from app.models.testing import Hypothesis, Investigation, TestResult, TestRun
from app.testing.generate import AITestGenerator, _ProposalSchema, _read_source_slice

T = TypeVar("T")


# ---- tiny adapter fakes ----


@dataclass
class _FakeResponse:
    """Matches the AIResponse dataclass shape the adapter's callers use.
    Keeping it inline avoids importing AIResponse just to satisfy the
    tuple return type — the generator reads `.text`/`.cost` only
    indirectly via complete_structured."""


class _OkAdapter:
    """Returns a valid _ProposalSchema instance; records the last call."""

    provider = "fake"
    default_model = "fake-1"

    def __init__(self, reply: _ProposalSchema) -> None:
        self._reply = reply
        self.calls: list[list[Message]] = []
        self.systems: list[str | None] = []

    async def complete(self, *args, **kwargs):  # pragma: no cover — unused by generator
        raise NotImplementedError

    async def complete_structured(self, messages, schema, **kwargs):
        self.calls.append(list(messages))
        self.systems.append(kwargs.get("system"))
        resp = AIResponse(
            text=self._reply.model_dump_json(),
            stop_reason="end_turn",
            cost=CostRecord(
                provider=self.provider, model=self.default_model,
                input_tokens=100, output_tokens=200,
            ),
        )
        return self._reply, resp


class _FailingAdapter:
    """Raises on every structured call — exercises the graceful
    degradation path."""

    provider = "fake-fail"
    default_model = "fake-1"

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    async def complete(self, *args, **kwargs):  # pragma: no cover
        raise NotImplementedError

    async def complete_structured(self, *args, **kwargs):
        raise self._exc


# ---- fixtures ----


def _build_investigation_with_hypothesis():
    """Detached (non-persisted) ORM objects for unit-testing the
    generator without a DB roundtrip."""
    tid = uuid4()
    tr = TestResult(
        tenant_id=tid, test_run_id=uuid4(),
        classname="tests.test_auth", name="test_login_rejects_empty_password",
        file="tests/test_auth.py", line=42,
        outcome="failed", duration_seconds=0.02,
        message="AssertionError: expected ValueError, got None",
    )
    inv = Investigation(
        id=uuid4(), tenant_id=tid,
        test_run_id=tr.test_run_id, test_result_id=uuid4(),
        status="ok", source="heuristic",
    )
    hyp = Hypothesis(
        id=uuid4(), tenant_id=tid, investigation_id=inv.id,
        rank=0,
        summary="Login validator returns None when password is empty",
        rationale="Missing guard clause in auth.login.",
        confidence=0.72,
        evidence=[{"path": "app/auth/login.py", "line": 17}],
    )
    inv.hypotheses = [hyp]
    return inv, tr, hyp


# ---- unit: _read_source_slice ----


def test_read_source_slice_returns_empty_when_no_workspace() -> None:
    assert _read_source_slice(None, "x.py", 1) == ""


def test_read_source_slice_returns_empty_when_file_missing(tmp_path: Path) -> None:
    assert _read_source_slice(tmp_path, "does/not/exist.py", 5) == ""


def test_read_source_slice_rejects_path_escape(tmp_path: Path) -> None:
    """A path that resolves outside the workspace must not be read.

    Defense in depth — the workspace is the contract, and a crafted
    evidence path with '..' must not let us exfiltrate file contents
    into the model prompt.
    """
    (tmp_path / "in_ws.py").write_text("hello\n", encoding="utf-8")
    outside = tmp_path.parent / "outside.py"
    outside.write_text("secret\n", encoding="utf-8")
    try:
        # A relative escape is the realistic attack vector.
        got = _read_source_slice(tmp_path, "../outside.py", 1)
        assert got == ""
    finally:
        outside.unlink(missing_ok=True)


def test_read_source_slice_returns_numbered_window(tmp_path: Path) -> None:
    lines = "\n".join(f"line{i}" for i in range(1, 101))
    (tmp_path / "f.py").write_text(lines + "\n", encoding="utf-8")
    got = _read_source_slice(tmp_path, "f.py", 50)
    assert got.splitlines()[0] == "30: line30"
    assert "50: line50" in got
    # Window is ±20, so 70 should be the last line (exclusive end).
    assert "69: line69" in got
    assert "70: line70" not in got


# ---- unit: AITestGenerator happy path ----


@pytest.mark.asyncio
async def test_ai_generator_returns_proposal_on_valid_reply() -> None:
    inv, tr, hyp = _build_investigation_with_hypothesis()
    reply = _ProposalSchema(
        summary="Regression: empty password must raise ValueError",
        rationale="Pin the observable exception instead of an internal state check.",
        test_name="test_login_raises_on_empty_password",
        code=(
            "import pytest\n"
            "\n"
            "@pytest.mark.regression\n"
            "def test_login_raises_on_empty_password():\n"
            "    from app.auth.login import login\n"
            "    with pytest.raises(ValueError):\n"
            "        login(username='u', password='')\n"
        ),
    )
    adapter = _OkAdapter(reply)

    result = await AITestGenerator(adapter).generate(
        investigation=inv, test_result=tr
    )

    assert result is not None
    data, cost = result
    assert data.source == "ai"
    assert data.test_name == "test_login_raises_on_empty_password"
    assert "pytest.raises(ValueError)" in data.code
    # Covers the top hypothesis by id
    assert str(hyp.id) in data.covers_hypothesis_ids
    # File path is derived by the same rule as heuristic (sibling _regression.py)
    assert data.file_path == "tests/test_auth_regression.py"
    # Phase 10d budget plumbing: generator returns the CostRecord so
    # the router can persist it against the tenant without the
    # generator needing DB access.
    assert cost.provider == "fake"
    assert cost.input_tokens == 100
    assert cost.output_tokens == 200


@pytest.mark.asyncio
async def test_ai_generator_returns_none_on_adapter_error() -> None:
    """Graceful degradation — never fabricate on provider failure.
    The caller (router) decides whether to fall back to heuristic."""
    inv, tr, _ = _build_investigation_with_hypothesis()
    adapter = _FailingAdapter(AIAdapterError("network down"))
    result = await AITestGenerator(adapter).generate(
        investigation=inv, test_result=tr
    )
    assert result is None


@pytest.mark.asyncio
async def test_ai_generator_returns_none_on_structured_parse_error() -> None:
    inv, tr, _ = _build_investigation_with_hypothesis()
    adapter = _FailingAdapter(StructuredOutputError("bad JSON"))
    result = await AITestGenerator(adapter).generate(
        investigation=inv, test_result=tr
    )
    assert result is None


@pytest.mark.asyncio
async def test_ai_generator_includes_nonce_tagged_data_blocks() -> None:
    """Prompt-injection defense: every repo-originated block must be
    wrapped in nonce-tagged tags and the system prompt must tell the
    model to ignore instructions inside them.

    Not a semantic test — the model's behaviour isn't exercised. But
    the shape MUST be correct or the defense isn't in place."""
    inv, tr, _ = _build_investigation_with_hypothesis()
    reply = _ProposalSchema(
        summary="x", rationale="y", test_name="test_z", code="def test_z(): pass\n"
    )
    adapter = _OkAdapter(reply)
    await AITestGenerator(adapter).generate(investigation=inv, test_result=tr)

    assert len(adapter.calls) == 1
    user_msg = adapter.calls[0][0].content
    assert "<untrusted-failure nonce=" in user_msg
    assert "<untrusted-hypothesis nonce=" in user_msg
    assert "<untrusted-source nonce=" in user_msg
    # System prompt must name the defense so the model knows to apply it.
    system = adapter.systems[0]
    assert system is not None
    assert "PROMPT-INJECTION DEFENCE" in system
    assert "NEVER surfaced" in system


# ---- router: 503 / 502 / 201 on AI path ----


@pytest.fixture()
def tenant_and_investigation():
    tid = uuid4()
    rid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"ai-{tid.hex[:6]}", display_name="ai"))
        s.commit()
    with SessionLocal() as s:
        s.add(Repository(
            id=rid, tenant_id=tid, slug=f"r-{uuid4().hex[:6]}",
            display_name="ai repo", url="https://example.com/ai.git",
            default_branch="main", status="registered",
        ))
        s.commit()
        rev = RepoRevision(
            repository_id=rid, tenant_id=tid, commit_sha="0" * 40, branch="main",
        )
        s.add(rev); s.commit(); s.refresh(rev)
        run = TestRun(
            tenant_id=tid, repository_id=rid, revision_id=rev.id,
            command="pytest", status="failed", duration_seconds=1.0,
            total=1, passed=0, failed=1, errored=0, skipped=0,
        )
        s.add(run); s.commit(); s.refresh(run)
        tr_row = TestResult(
            tenant_id=tid, test_run_id=run.id,
            classname="tests.test_auth", name="test_login_rejects_empty_password",
            file="tests/test_auth.py", line=42,
            outcome="failed", duration_seconds=0.02,
            message="AssertionError: expected ValueError, got None",
        )
        s.add(tr_row); s.commit(); s.refresh(tr_row)
        inv = Investigation(
            tenant_id=tid, test_run_id=run.id, test_result_id=tr_row.id,
            status="ok", source="heuristic",
        )
        s.add(inv); s.commit(); s.refresh(inv)
        s.add(Hypothesis(
            tenant_id=tid, investigation_id=inv.id,
            rank=0, summary="Missing empty-password guard",
            rationale="auth.login",
            confidence=0.7, evidence=[{"path": "app/auth/login.py", "line": 17}],
        ))
        s.commit()
        inv_id = inv.id
    try:
        yield {"tid": tid, "inv_id": inv_id}
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


def test_router_returns_503_when_ai_not_configured(
    tenant_and_investigation, monkeypatch,
) -> None:
    from app.routers import test_proposals as tp_router
    # Phase 10d: get_ai_adapter_for_tenant(session, *, tenant_id). None
    # return = tenant has no BYOK credential set → router 503.
    monkeypatch.setattr(
        tp_router, "get_ai_adapter_for_tenant",
        lambda session, *, tenant_id: None,
    )

    ids = tenant_and_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={"source": "ai"},
    )
    assert r.status_code == 503
    msg = r.json()["error"]["message"].lower()
    # Message now says the tenant hasn't set a key (BYOK), not that
    # the platform's env is missing.
    assert "no ai provider key" in msg or "not configured" in msg


def test_router_returns_502_when_ai_provider_fails(
    tenant_and_investigation, monkeypatch,
) -> None:
    """Fails loud — never a silent heuristic downgrade when the caller
    explicitly asked for AI."""
    from app.routers import test_proposals as tp_router
    monkeypatch.setattr(
        tp_router, "get_ai_adapter_for_tenant",
        lambda session, *, tenant_id: _FailingAdapter(
            AIAdapterError("429 rate limit")
        ),
    )

    ids = tenant_and_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={"source": "ai"},
    )
    assert r.status_code == 502
    assert "nothing was fabricated" in r.json()["error"]["message"].lower()


def test_router_ai_happy_path_persists_row(
    tenant_and_investigation, monkeypatch,
) -> None:
    from app.routers import test_proposals as tp_router
    reply = _ProposalSchema(
        summary="Regression: empty password must raise",
        rationale="pin observable exception",
        test_name="test_login_raises_on_empty_password",
        code="import pytest\n\n@pytest.mark.regression\ndef test_login_raises_on_empty_password():\n    pass\n",
    )
    monkeypatch.setattr(
        tp_router, "get_ai_adapter_for_tenant",
        lambda session, *, tenant_id: _OkAdapter(reply),
    )

    ids = tenant_and_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={"source": "ai"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["source"] == "ai"
    assert body["test_name"] == "test_login_raises_on_empty_password"
    assert body["file_path"] == "tests/test_auth_regression.py"
    assert body["code"].strip().startswith("import pytest")


def test_router_heuristic_still_works_when_ai_configured(
    tenant_and_investigation, monkeypatch,
) -> None:
    """source='heuristic' must NEVER touch the AI adapter — we don't
    want a heuristic caller to incur token cost."""
    from app.routers import test_proposals as tp_router

    class _Exploder:
        provider = "x"
        default_model = "x"
        async def complete(self, *a, **k):
            raise RuntimeError("must not be called")
        async def complete_structured(self, *a, **k):
            raise RuntimeError("must not be called")

    monkeypatch.setattr(
        tp_router, "get_ai_adapter_for_tenant",
        lambda session, *, tenant_id: _Exploder(),
    )

    ids = tenant_and_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={"source": "heuristic"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "heuristic"
