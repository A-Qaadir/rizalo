"""Phase 7f \u2014 observability metrics."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import app
from app.models.identity import Tenant
from app.models.repository import RepoRevision, Repository
from app.models.testing import Investigation, TestResult, TestRun
from app.models.repair import ArenaEntry, ArenaRun, RepairCandidate
from app.observability import metrics as metrics_mod


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


@pytest.fixture(autouse=True)
def reset_metrics():
    metrics_mod._reset_for_tests()
    yield
    metrics_mod._reset_for_tests()


def _value(counter, **labels) -> float:
    """Pull a labelled counter's current value, defaulting to 0."""
    try:
        return counter.labels(**labels)._value.get()  # noqa: SLF001
    except Exception:
        return 0.0


def _unlabelled_value(counter) -> float:
    return counter._value.get()  # noqa: SLF001


# ---- /metrics endpoint ----


def test_metrics_endpoint_404_without_token(monkeypatch) -> None:
    monkeypatch.delenv("METRICS_TOKEN", raising=False)
    client = TestClient(app)
    r = client.get("/metrics")
    assert r.status_code == 404


def test_metrics_endpoint_401_without_bearer(monkeypatch) -> None:
    monkeypatch.setenv("METRICS_TOKEN", "scrape-me")
    client = TestClient(app)
    r = client.get("/metrics")
    assert r.status_code == 401


def test_metrics_endpoint_401_with_wrong_bearer(monkeypatch) -> None:
    monkeypatch.setenv("METRICS_TOKEN", "scrape-me")
    client = TestClient(app)
    r = client.get("/metrics", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_metrics_endpoint_200_with_bearer(monkeypatch) -> None:
    monkeypatch.setenv("METRICS_TOKEN", "scrape-me")
    client = TestClient(app)
    r = client.get("/metrics", headers={"Authorization": "Bearer scrape-me"})
    assert r.status_code == 200
    body = r.text
    # Standard Prometheus text format: TYPE lines + sample lines.
    assert "# TYPE rizalo_http_requests_total counter" in body
    assert "rizalo_http_requests_total" in body


# ---- HTTP middleware increments request + histogram ----


def test_http_requests_counter_increments(monkeypatch) -> None:
    monkeypatch.setenv("METRICS_TOKEN", "scrape-me")
    client = TestClient(app)
    # One request against a known route — the exact path varies by
    # router registration, so we assert on the method/status shape,
    # not a specific path.
    client.get("/tenants/00000000-0000-0000-0000-000000000001/tokens")
    r = client.get("/metrics", headers={"Authorization": "Bearer scrape-me"})
    assert r.status_code == 200
    body = r.text
    # The template path /tenants/{tenant_id}/tokens shows up (keeps
    # cardinality bounded); method is GET; status is either 200 (dev
    # env resolved principal) or 404 (cross-tenant).
    assert 'path="/tenants/{tenant_id}/tokens"' in body
    assert 'method="GET"' in body


# ---- memory search records the keyword-match signal ----


@pytest.fixture()
def tenant_with_repo():
    tid = uuid4()
    rid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"o-{tid.hex[:6]}", display_name="o"))
        s.commit()
    with SessionLocal() as s:
        s.add(Repository(
            id=rid, tenant_id=tid, slug=f"r-{uuid4().hex[:6]}",
            display_name="o repo", url="https://example.com/o.git",
            default_branch="main", status="registered",
        ))
        s.commit()
    try:
        yield tid, rid
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def test_memory_search_records_keyword_match_label(tenant_with_repo) -> None:
    from app.memory.retrieve import MemoryRetriever
    from app.models.repair import MemoryEntry

    tid, rid = tenant_with_repo
    with SessionLocal() as s:
        s.add(MemoryEntry(
            tenant_id=tid, repository_id=rid, kind="note",
            title="session token refresh race",
            body="x", payload={},
        ))
        s.commit()
    with SessionLocal() as s:
        # "yes" case: query shares a long-enough token with the title.
        MemoryRetriever(s).search(tenant_id=tid, repository_id=rid, query="refresh")
        # "no" case: query shares nothing with the only indexed title.
        MemoryRetriever(s).search(tenant_id=tid, repository_id=rid, query="xylophone")

    yes = _value(metrics_mod.memory_search_queries_total, keyword_match="yes")
    no_ = _value(metrics_mod.memory_search_queries_total, keyword_match="no")
    assert yes == 1.0
    assert no_ == 1.0


# ---- release decisions increment the counter ----


def test_release_decision_increments_counter(tenant_with_repo) -> None:
    tid, rid = tenant_with_repo
    invid = uuid4()
    with SessionLocal() as s:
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
            tenant_id=tid, test_run_id=run.id, classname="t", name="t",
            file="t.py", line=1, outcome="failed", duration_seconds=0.1, message="x",
        )
        s.add(tr); s.commit(); s.refresh(tr)
        inv = Investigation(
            id=invid, tenant_id=tid, test_run_id=run.id, test_result_id=tr.id,
            status="ok", source="heuristic",
        )
        s.add(inv); s.commit()
        cand = RepairCandidate(
            tenant_id=tid, investigation_id=invid,
            source="manual", summary="s", rationale="r",
            diff="--- a/x\n+++ b/x\n@@\n+p\n", status="proposed",
        )
        s.add(cand); s.commit(); s.refresh(cand)
        ar = ArenaRun(
            tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_repair_id=cand.id, winner_rationale="t", status="completed",
        )
        s.add(ar); s.commit(); s.refresh(ar)
        s.add(ArenaEntry(
            tenant_id=tid, arena_run_id=ar.id, repair_candidate_id=cand.id,
            verdict="fixed", risk_score=10.0, risk_band="low",
            diff_size=8, rank=1, notes="",
        ))
        s.commit()
        arena_id = ar.id

    # Reset the rate limiter so previous-test state doesn't bleed in.
    from app.ratelimit import deps as rl_deps
    from app.ratelimit.limiter import InMemoryLimiter
    rl_deps.set_limiter(InMemoryLimiter())

    client = TestClient(app)
    r = client.post(
        f"/repositories/{rid}/release-decisions", headers=_auth(tid),
        json={
            "release_ref": "v", "commit_sha": "a" * 40,
            "arena_run_id": str(arena_id),
        },
    )
    assert r.status_code == 201

    passed = _value(metrics_mod.release_decisions_total, decision="pass", rule="pass")
    assert passed == 1.0
