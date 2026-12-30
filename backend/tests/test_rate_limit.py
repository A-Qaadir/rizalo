"""Phase 7e \u2014 rate limit unit + integration."""

from __future__ import annotations

import time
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
from app.ratelimit import deps as ratelimit_deps
from app.ratelimit.limiter import InMemoryLimiter


# ---- unit: InMemoryLimiter ----


def test_in_memory_allows_up_to_limit_then_blocks() -> None:
    lim = InMemoryLimiter()
    allowed = [lim.check("k", limit=3, per_seconds=60).allowed for _ in range(5)]
    # First three allowed; next two blocked (bucket started full at 3).
    assert allowed == [True, True, True, False, False]


def test_in_memory_refills_over_time(monkeypatch) -> None:
    lim = InMemoryLimiter()
    # Drain the bucket at t=0.
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    for _ in range(5):
        lim.check("k", limit=5, per_seconds=10)
    assert lim.check("k", limit=5, per_seconds=10).allowed is False

    # Advance virtual time by 6 seconds → 3 tokens refilled (rate=0.5/s).
    now[0] = 106.0
    results = [lim.check("k", limit=5, per_seconds=10).allowed for _ in range(4)]
    assert results[:3] == [True, True, True]
    assert results[3] is False


def test_in_memory_retry_after_reflects_time_to_one_token(monkeypatch) -> None:
    lim = InMemoryLimiter()
    now = [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    for _ in range(10):
        lim.check("k", limit=10, per_seconds=60)
    d = lim.check("k", limit=10, per_seconds=60)
    assert d.allowed is False
    # limit 10 / 60s = 1/6 tok/s; one token in 6s.
    assert 5.9 < d.retry_after_seconds < 6.1


def test_in_memory_keys_are_isolated() -> None:
    lim = InMemoryLimiter()
    for _ in range(3):
        assert lim.check("a", limit=3, per_seconds=60).allowed
    # Key "b" starts fresh and is unaffected.
    assert lim.check("b", limit=3, per_seconds=60).allowed


def test_in_memory_rejects_bad_args() -> None:
    lim = InMemoryLimiter()
    with pytest.raises(ValueError):
        lim.check("k", limit=0, per_seconds=60)
    with pytest.raises(ValueError):
        lim.check("k", limit=10, per_seconds=0)


# ---- integration: release-decision route returns 429 with headers ----


@pytest.fixture()
def seeded_arena_and_repo():
    tid = uuid4()
    rid = uuid4()
    invid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"rl-{tid.hex[:6]}", display_name="rl"))
        s.commit()
    with SessionLocal() as s:
        s.add(Repository(
            id=rid, tenant_id=tid, slug=f"r-{uuid4().hex[:6]}",
            display_name="rl repo", url="https://example.com/rl.git",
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
            source="manual", summary="s", rationale="r", diff="--- a/x\n+++ b/x\n@@\n+p\n",
            status="proposed",
        )
        s.add(cand); s.commit(); s.refresh(cand)
        ar = ArenaRun(
            tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_repair_id=cand.id, winner_rationale="test",
            status="completed",
        )
        s.add(ar); s.commit(); s.refresh(ar)
        s.add(ArenaEntry(
            tenant_id=tid, arena_run_id=ar.id, repair_candidate_id=cand.id,
            verdict="fixed", risk_score=10.0, risk_band="low",
            diff_size=8, rank=1, notes="",
        ))
        s.commit()
        arena_id = ar.id
    try:
        yield tid, rid, arena_id
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


def test_release_decision_returns_429_with_retry_after(seeded_arena_and_repo, monkeypatch) -> None:
    tid, rid, arena_id = seeded_arena_and_repo

    # Install a fresh in-memory limiter so the test doesn't share
    # state with other tests in the same process.
    fresh = InMemoryLimiter()
    ratelimit_deps.set_limiter(fresh)

    # Freeze monotonic time so the bucket doesn't refill during the
    # ~1s loop — otherwise the test is flaky in the full suite.
    from app.ratelimit import limiter as limiter_mod
    frozen = [0.0]
    monkeypatch.setattr(limiter_mod.time, "monotonic", lambda: frozen[0])

    client = TestClient(app)
    body = {
        "release_ref": "refs/heads/main",
        "commit_sha": "a" * 40,
        "arena_run_id": str(arena_id),
    }

    # Drain the per-route budget (60/min).
    # The decision endpoint is INSERT-only per (arena, sha); every
    # call succeeds at the business layer. We care here that the
    # LIMITER is what refuses excess requests.
    statuses: list[int] = []
    for i in range(62):
        body_i = dict(body, commit_sha=f"{i:040x}")
        r = client.post(f"/repositories/{rid}/release-decisions", headers=_auth(tid), json=body_i)
        statuses.append(r.status_code)
    allowed = sum(1 for s in statuses if s == 201)
    blocked = sum(1 for s in statuses if s == 429)
    assert allowed == 60, f"expected 60 allowed, got {allowed} (statuses: {statuses[:5]}...)"
    assert blocked == 2, f"expected 2 blocked, got {blocked}"

    # Last response is 429 with Retry-After + rate limit headers.
    last = client.post(f"/repositories/{rid}/release-decisions", headers=_auth(tid), json=body)
    assert last.status_code == 429
    assert int(last.headers["Retry-After"]) >= 1
    assert last.headers["X-RateLimit-Limit"] == "60"
    assert last.headers["X-RateLimit-Remaining"] == "0"


def test_release_decision_different_tenants_dont_share_budget(seeded_arena_and_repo, monkeypatch) -> None:
    """A noisy tenant must not starve a quiet one."""
    tid, rid, arena_id = seeded_arena_and_repo

    # Freeze monotonic time (see previous test for why).
    from app.ratelimit import limiter as limiter_mod
    frozen = [0.0]
    monkeypatch.setattr(limiter_mod.time, "monotonic", lambda: frozen[0])

    # Second tenant with its own repo + arena.
    tid2 = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid2, slug=f"rl2-{tid2.hex[:6]}", display_name="rl2"))
        s.commit()
    try:
        rid2 = uuid4()
        invid2 = uuid4()
        with SessionLocal() as s:
            s.add(Repository(
                id=rid2, tenant_id=tid2, slug=f"r-{uuid4().hex[:6]}",
                display_name="rl2 repo", url="https://example.com/rl2.git",
                default_branch="main", status="registered",
            ))
            s.commit()
            rev2 = RepoRevision(
                repository_id=rid2, tenant_id=tid2, commit_sha="1" * 40, branch="main",
            )
            s.add(rev2); s.commit(); s.refresh(rev2)
            run = TestRun(
                tenant_id=tid2, repository_id=rid2, revision_id=rev2.id,
                command="pytest", status="failed", duration_seconds=1.0,
                total=1, passed=0, failed=1, errored=0, skipped=0,
            )
            s.add(run); s.commit(); s.refresh(run)
            tr = TestResult(
                tenant_id=tid2, test_run_id=run.id, classname="t", name="t",
                file="t.py", line=1, outcome="failed", duration_seconds=0.1, message="x",
            )
            s.add(tr); s.commit(); s.refresh(tr)
            inv = Investigation(
                id=invid2, tenant_id=tid2, test_run_id=run.id, test_result_id=tr.id,
                status="ok", source="heuristic",
            )
            s.add(inv); s.commit()
            cand = RepairCandidate(
                tenant_id=tid2, investigation_id=invid2,
                source="manual", summary="s", rationale="r",
                diff="--- a/x\n+++ b/x\n@@\n+p\n", status="proposed",
            )
            s.add(cand); s.commit(); s.refresh(cand)
            ar = ArenaRun(
                tenant_id=tid2, repository_id=rid2, investigation_id=invid2,
                winner_repair_id=cand.id, winner_rationale="t", status="completed",
            )
            s.add(ar); s.commit(); s.refresh(ar)
            s.add(ArenaEntry(
                tenant_id=tid2, arena_run_id=ar.id, repair_candidate_id=cand.id,
                verdict="fixed", risk_score=10.0, risk_band="low",
                diff_size=8, rank=1, notes="",
            ))
            s.commit()
            arena_id2 = ar.id

        fresh = InMemoryLimiter()
        ratelimit_deps.set_limiter(fresh)

        client = TestClient(app)
        # Drain tenant A.
        for i in range(60):
            client.post(
                f"/repositories/{rid}/release-decisions",
                headers=_auth(tid),
                json={
                    "release_ref": "v", "commit_sha": f"{i:040x}",
                    "arena_run_id": str(arena_id),
                },
            )
        a_blocked = client.post(
            f"/repositories/{rid}/release-decisions",
            headers=_auth(tid),
            json={"release_ref": "v", "commit_sha": "e" * 40, "arena_run_id": str(arena_id)},
        )
        assert a_blocked.status_code == 429

        # Tenant B STILL has full budget.
        b_ok = client.post(
            f"/repositories/{rid2}/release-decisions",
            headers=_auth(tid2),
            json={"release_ref": "v", "commit_sha": "f" * 40, "arena_run_id": str(arena_id2)},
        )
        assert b_ok.status_code == 201
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid2})
