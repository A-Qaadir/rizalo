"""Phase 10a — test-proposal generator + router."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import app
from app.models.identity import Tenant
from app.models.repository import RepoRevision, Repository
from app.models.testing import Hypothesis, Investigation, TestResult, TestRun
from app.models.testing_ext import TestProposal
from app.testing.generate import HeuristicTestGenerator, _proposed_test_path, _slugify

# ---- unit: slug + path helpers ----


@pytest.mark.parametrize(
    "raw,expected_prefix",
    [
        ("foo bar", "foo_bar"),
        ("  Something WEIRD!!  ", "something_weird"),
        ("", "failure"),
        ("a" * 200, "a" * 48),
    ],
)
def test_slugify_is_bounded_and_safe(raw, expected_prefix) -> None:
    out = _slugify(raw)
    assert out.startswith(expected_prefix)
    assert all(c.isalnum() or c == "_" for c in out)
    assert len(out) <= 48


@pytest.mark.parametrize(
    "src,expected",
    [
        ("tests/test_auth.py", "tests/test_auth_regression.py"),
        ("tests/test_deep/test_x.py", "tests/test_x_regression.py"),
        ("src/foo.py", "tests/test_foo_regression.py"),
        ("unknown.py", "tests/test_unknown_regression.py"),
    ],
)
def test_proposed_path_never_overwrites_source(src, expected) -> None:
    assert _proposed_test_path(src) == expected


# ---- integration: real rows through the generator + router ----


@pytest.fixture()
def tenant_and_investigation():
    tid = uuid4()
    rid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"tp-{tid.hex[:6]}", display_name="tp"))
        s.commit()
    with SessionLocal() as s:
        s.add(Repository(
            id=rid, tenant_id=tid, slug=f"r-{uuid4().hex[:6]}",
            display_name="tp repo", url="https://example.com/tp.git",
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
        tr = TestResult(
            tenant_id=tid, test_run_id=run.id,
            classname="tests.test_auth", name="test_login_rejects_empty_password",
            file="tests/test_auth.py", line=42,
            outcome="failed", duration_seconds=0.02,
            message="AssertionError: expected ValueError, got None",
        )
        s.add(tr); s.commit(); s.refresh(tr)
        inv = Investigation(
            tenant_id=tid, test_run_id=run.id, test_result_id=tr.id,
            status="ok", source="heuristic",
        )
        s.add(inv); s.commit(); s.refresh(inv)
        hyp = Hypothesis(
            tenant_id=tid, investigation_id=inv.id,
            rank=0,
            summary="Login validator returns None when password is empty",
            rationale="Traceback points at auth.login; the guard clause is missing.",
            confidence=0.72,
            evidence=[{"path": "app/auth/login.py", "line": 17}],
        )
        s.add(hyp); s.commit(); s.refresh(hyp)
        inv_id = inv.id
        hyp_id = hyp.id
    try:
        yield {"tid": tid, "rid": rid, "inv_id": inv_id, "hyp_id": hyp_id}
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


# ---- generator: shape of the produced proposal ----


def test_heuristic_generator_produces_reviewable_scaffold(tenant_and_investigation) -> None:
    ids = tenant_and_investigation
    with SessionLocal() as s:
        inv = s.get(Investigation, ids["inv_id"])
        tr = s.get(TestResult, inv.test_result_id)
        data = HeuristicTestGenerator().generate(investigation=inv, test_result=tr)

    # Shape guarantees:
    assert data.source == "heuristic"
    assert data.file_path == "tests/test_auth_regression.py"
    assert data.test_name.startswith("test_regression_test_login_rejects_empty_password_")
    assert str(ids["hyp_id"]) in data.covers_hypothesis_ids

    # Content guarantees:
    assert "pytest" in data.code
    assert f"def {data.test_name}" in data.code
    # The scaffold deliberately refuses to fabricate the assertion —
    # it leaves a clear TODO + a pytest.fail placeholder so it cannot
    # silently pass if someone runs it by accident.
    assert "TODO" in data.code
    assert "pytest.fail(" in data.code
    # The observed failure message appears in the test's docstring so
    # the reviewer sees what the platform actually saw, not a
    # paraphrase.
    assert "expected ValueError, got None" in data.code


def test_heuristic_generator_with_no_hypotheses() -> None:
    """If the investigation ranked zero hypotheses, the generator
    still produces something useful — a scaffold pinned to the
    failing test's file. No fabrication."""
    # Build a minimal in-memory investigation with an empty hypothesis
    # list. We don't commit it — just pass the ORM objects.
    tr = TestResult(
        tenant_id=uuid4(), test_run_id=uuid4(),
        classname="t", name="test_x",
        file="src/lib.py", line=3,
        outcome="failed", duration_seconds=0.01,
        message="ZeroDivisionError",
    )
    inv = Investigation(
        id=uuid4(), tenant_id=tr.tenant_id,
        test_run_id=tr.test_run_id, test_result_id=uuid4(),
        status="ok", source="heuristic",
    )
    inv.hypotheses = []

    data = HeuristicTestGenerator().generate(investigation=inv, test_result=tr)
    assert data.covers_hypothesis_ids == []
    assert data.file_path == "tests/test_lib_regression.py"
    assert "No ranked hypothesis yet" in data.code


# ---- router: POST creates, GET lists ----


def test_post_creates_test_proposal(tenant_and_investigation) -> None:
    ids = tenant_and_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={},  # defaults source="heuristic"
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["source"] == "heuristic"
    assert body["status"] == "proposed"
    assert body["investigation_id"] == str(ids["inv_id"])
    assert body["file_path"] == "tests/test_auth_regression.py"
    assert str(ids["hyp_id"]) in body["covers_hypothesis_ids"]


def test_get_lists_proposals_newest_first(tenant_and_investigation) -> None:
    ids = tenant_and_investigation
    client = TestClient(app)
    for _ in range(2):
        r = client.post(
            f"/investigations/{ids['inv_id']}/test-proposals",
            headers=_auth(ids["tid"]),
            json={"source": "heuristic"},
        )
        assert r.status_code == 201, r.text

    r = client.get(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
    )
    assert r.status_code == 200
    proposals = r.json()["proposals"]
    assert len(proposals) == 2
    # Ordering: created_at DESC
    t0 = proposals[0]["created_at"]
    t1 = proposals[1]["created_at"]
    assert t0 >= t1


def test_ai_source_without_adapter_returns_503_not_silent_downgrade(
    tenant_and_investigation,
) -> None:
    """Fail loud when AI is requested but no provider is configured —
    never quietly downgrade to heuristic under the 'ai' label. The
    caller must know their preference didn't take effect.

    (Updated in Phase 10b: used to be 501 'not implemented' when AI
    simply wasn't wired; now 503 'not configured' reflects the real
    runtime state — AI IS wired, but no ANTHROPIC_API_KEY is set in
    the CI environment.)
    """
    ids = tenant_and_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={"source": "ai"},
    )
    assert r.status_code == 503
    assert "not configured" in r.json()["error"]["message"].lower()


def test_cross_tenant_returns_404(tenant_and_investigation) -> None:
    """Regression: tenanted endpoints return 404, never 403."""
    ids = tenant_and_investigation
    # Second tenant with no rights to the first tenant's investigation
    other = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=other, slug=f"o-{other.hex[:6]}", display_name="o"))
        s.commit()
    try:
        client = TestClient(app)
        r = client.post(
            f"/investigations/{ids['inv_id']}/test-proposals",
            headers=_auth(other),
            json={},
        )
        assert r.status_code == 404
        r = client.get(
            f"/investigations/{ids['inv_id']}/test-proposals",
            headers=_auth(other),
        )
        assert r.status_code == 404
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": other})


def test_persisted_row_matches_response(tenant_and_investigation) -> None:
    ids = tenant_and_investigation
    client = TestClient(app)
    r = client.post(
        f"/investigations/{ids['inv_id']}/test-proposals",
        headers=_auth(ids["tid"]),
        json={},
    )
    assert r.status_code == 201
    proposal_id = r.json()["id"]

    with SessionLocal() as s:
        row = s.get(TestProposal, UUID(proposal_id))
        assert row is not None
        assert row.tenant_id == ids["tid"]
        assert row.investigation_id == ids["inv_id"]
        assert row.source == "heuristic"
        assert row.status == "proposed"
        # code lives in the DB as-is (not truncated by schema limits)
        assert "pytest.fail" in row.code
