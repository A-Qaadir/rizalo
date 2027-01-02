"""Phase 11c — investigations router tests (real Postgres)."""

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


@pytest.fixture()
def seeded():
    """Two repos under tenant A, one with an investigation + two
    hypotheses; plus tenant B for cross-tenant tests."""
    ta, tb = uuid4(), uuid4()
    with SessionLocal() as s:
        s.add_all([
            Tenant(id=ta, slug=f"ia-{ta.hex[:6]}", display_name="IA"),
            Tenant(id=tb, slug=f"ib-{tb.hex[:6]}", display_name="IB"),
        ])
        s.commit()

    ra = uuid4()
    with SessionLocal() as s:
        s.add(Repository(
            id=ra, tenant_id=ta,
            slug=f"r-{uuid4().hex[:6]}",
            display_name="A repo", url="https://example.com/a.git",
            default_branch="main", status="registered",
        ))
        s.commit()
        rev = RepoRevision(
            repository_id=ra, tenant_id=ta,
            commit_sha="0" * 40, branch="main",
        )
        s.add(rev); s.commit(); s.refresh(rev)
        run = TestRun(
            tenant_id=ta, repository_id=ra, revision_id=rev.id,
            command="pytest", status="failed", duration_seconds=1.2,
            total=3, passed=2, failed=1, errored=0, skipped=0,
        )
        s.add(run); s.commit(); s.refresh(run)
        tr_row = TestResult(
            tenant_id=ta, test_run_id=run.id,
            classname="tests.test_auth",
            name="test_login_rejects_empty_password",
            file="tests/test_auth.py", line=42,
            outcome="failed", duration_seconds=0.02,
            message="AssertionError: expected ValueError, got None",
            traceback="Traceback (most recent call last):\n  File …",
        )
        s.add(tr_row); s.commit(); s.refresh(tr_row)
        inv = Investigation(
            tenant_id=ta, test_run_id=run.id, test_result_id=tr_row.id,
            status="ok", source="heuristic",
        )
        s.add(inv); s.commit(); s.refresh(inv)
        s.add_all([
            Hypothesis(
                tenant_id=ta, investigation_id=inv.id,
                rank=0,
                summary="Login validator returns None when password is empty",
                rationale="Missing guard clause in auth.login.",
                confidence=0.72,
                evidence=[{"path": "app/auth/login.py", "line": 17}],
            ),
            Hypothesis(
                tenant_id=ta, investigation_id=inv.id,
                rank=1,
                summary="Upstream validator changed its error signature",
                rationale="Pydantic v2 validator signature drift.",
                confidence=0.18,
                evidence=[],
            ),
        ])
        s.commit()
        inv_id = inv.id

    try:
        yield {"ta": ta, "tb": tb, "ra": ra, "inv_id": inv_id}
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM tenants WHERE id IN (:a, :b)"),
                {"a": ta, "b": tb},
            )


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


# ---- list by repository --------------------------------------------


def test_list_returns_investigations_newest_first(seeded) -> None:
    client = TestClient(app)
    r = client.get(
        f"/repositories/{seeded['ra']}/investigations",
        headers=_auth(seeded["ta"]),
    )
    assert r.status_code == 200, r.text
    items = r.json()["investigations"]
    assert len(items) == 1
    one = items[0]
    assert one["id"] == str(seeded["inv_id"])
    assert one["status"] == "ok"
    assert one["source"] == "heuristic"
    assert one["failing_test"]["name"] == "test_login_rejects_empty_password"
    assert one["failing_test"]["file"] == "tests/test_auth.py"
    assert one["top_hypothesis_summary"].startswith("Login validator")


def test_list_cross_tenant_returns_404(seeded) -> None:
    """Never 403 — the standard leak-proof convention."""
    client = TestClient(app)
    r = client.get(
        f"/repositories/{seeded['ra']}/investigations",
        headers=_auth(seeded["tb"]),
    )
    assert r.status_code == 404


def test_list_unknown_repo_also_404(seeded) -> None:
    client = TestClient(app)
    r = client.get(
        f"/repositories/{uuid4()}/investigations",
        headers=_auth(seeded["ta"]),
    )
    assert r.status_code == 404


def test_list_empty_when_no_investigations(seeded) -> None:
    """A brand-new repo with no test runs returns an empty list, not 404."""
    client = TestClient(app)
    new_repo = uuid4()
    with SessionLocal() as s:
        s.add(Repository(
            id=new_repo, tenant_id=seeded["ta"],
            slug=f"r2-{uuid4().hex[:6]}",
            display_name="fresh", url="https://example.com/f.git",
            default_branch="main", status="registered",
        ))
        s.commit()

    r = client.get(
        f"/repositories/{new_repo}/investigations",
        headers=_auth(seeded["ta"]),
    )
    assert r.status_code == 200
    assert r.json() == {"investigations": []}


# ---- get one detail -------------------------------------------------


def test_get_detail_returns_all_hypotheses_ranked(seeded) -> None:
    client = TestClient(app)
    r = client.get(
        f"/investigations/{seeded['inv_id']}", headers=_auth(seeded["ta"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "ok"
    assert body["failing_test"]["message"].startswith("AssertionError")
    hyps = body["hypotheses"]
    assert len(hyps) == 2
    # ranked asc
    assert hyps[0]["rank"] == 0
    assert hyps[1]["rank"] == 1
    assert hyps[0]["confidence"] > hyps[1]["confidence"]
    # evidence carried through
    assert hyps[0]["evidence"][0]["path"] == "app/auth/login.py"


def test_get_detail_cross_tenant_returns_404(seeded) -> None:
    client = TestClient(app)
    r = client.get(
        f"/investigations/{seeded['inv_id']}", headers=_auth(seeded["tb"]),
    )
    assert r.status_code == 404


def test_get_detail_unknown_id_returns_404(seeded) -> None:
    client = TestClient(app)
    r = client.get(
        f"/investigations/{uuid4()}", headers=_auth(seeded["ta"]),
    )
    assert r.status_code == 404
