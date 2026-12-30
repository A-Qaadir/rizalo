"""Phase 6g — Release Guardian: block/warn/pass rules.

We don't need the sandbox here. Each test seeds an ArenaRun (+
ArenaEntry rows) directly and calls the guardian. The service is
pure business logic given a fixed arena state.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import app
from app.models.identity import Tenant
from app.models.repair import (
    ArenaEntry,
    ArenaRun,
    RepairCandidate,
    ReleaseDecision,
)
from app.models.repository import RepoRevision, Repository
from app.models.testing import Investigation, TestResult, TestRun
from app.release.guardian import ReleaseGuardian


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


@pytest.fixture()
def seeded_repo():
    tid = uuid4()
    rid = uuid4()
    invid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"g-{tid.hex[:6]}", display_name="g"))
        s.commit()
    with SessionLocal() as s:
        repo = Repository(
            id=rid,
            tenant_id=tid, slug=f"r-{uuid4().hex[:6]}", display_name="repo",
            url="https://example.com/g.git", default_branch="main", status="registered",
        )
        s.add(repo); s.commit()
        rev = RepoRevision(
            repository_id=rid, tenant_id=tid, commit_sha="0" * 40, branch="main",
        )
        s.add(rev); s.commit()
        run = TestRun(
            tenant_id=tid, repository_id=rid, revision_id=rev.id,
            command="pytest", status="failed", duration_seconds=1.0,
            total=1, passed=0, failed=1, errored=0, skipped=0,
        )
        s.add(run); s.commit()
        tr = TestResult(
            tenant_id=tid, test_run_id=run.id,
            classname="t", name="t_x", file="tests/t.py", line=1,
            outcome="failed", duration_seconds=0.1, message="err",
        )
        s.add(tr); s.commit()
        inv = Investigation(
            id=invid,
            tenant_id=tid, test_run_id=run.id, test_result_id=tr.id,
            status="ok", source="heuristic",
        )
        s.add(inv); s.commit()
    try:
        yield tid, rid, invid
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def _mk_arena(
    session,
    *,
    tenant_id: UUID,
    repository_id: UUID,
    investigation_id: UUID,
    winner_verdict: str | None,
    winner_risk_band: str | None,
    winner_risk_score: float | None,
    status_: str = "completed",
) -> ArenaRun:
    cand = RepairCandidate(
        tenant_id=tenant_id,
        investigation_id=investigation_id,
        source="manual", summary="s", rationale="r",
        diff="--- a/x\n+++ b/x\n@@\n+pass\n",
        status="proposed",
    )
    session.add(cand); session.commit(); session.refresh(cand)
    ar = ArenaRun(
        tenant_id=tenant_id,
        repository_id=repository_id,
        investigation_id=investigation_id,
        winner_repair_id=cand.id if winner_verdict == "fixed" else None,
        winner_rationale="test",
        status=status_,
    )
    session.add(ar); session.commit(); session.refresh(ar)
    session.add(ArenaEntry(
        tenant_id=tenant_id,
        arena_run_id=ar.id,
        repair_candidate_id=cand.id,
        verdict=winner_verdict or "not_fixed",
        risk_score=winner_risk_score,
        risk_band=winner_risk_band,
        diff_size=42,
        rank=1,
        notes="",
    ))
    session.commit()
    session.refresh(ar)
    return ar


# ---- unit: rules ----


def test_guardian_blocks_when_arena_has_no_winner(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    with SessionLocal() as s:
        ar = _mk_arena(
            s, tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_verdict="regressed", winner_risk_band=None, winner_risk_score=None,
            status_="no_winner",
        )
        repo = s.get(Repository, rid)
        out = ReleaseGuardian(s).decide(
            repository=repo, release_ref="v1", commit_sha="a" * 40, arena=ar,
        )
    assert out.decision == "block"
    assert out.rule == "no_winner"


def test_guardian_blocks_on_severe_risk(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    with SessionLocal() as s:
        ar = _mk_arena(
            s, tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_verdict="fixed", winner_risk_band="severe", winner_risk_score=84.0,
        )
        repo = s.get(Repository, rid)
        out = ReleaseGuardian(s).decide(
            repository=repo, release_ref="v1", commit_sha="b" * 40, arena=ar,
        )
    assert out.decision == "block"
    assert out.rule == "severe_risk"
    assert "84.0" in out.rationale


def test_guardian_warns_on_high_risk(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    with SessionLocal() as s:
        ar = _mk_arena(
            s, tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_verdict="fixed", winner_risk_band="high", winner_risk_score=62.0,
        )
        repo = s.get(Repository, rid)
        out = ReleaseGuardian(s).decide(
            repository=repo, release_ref="v1", commit_sha="c" * 40, arena=ar,
        )
    assert out.decision == "warn"
    assert out.rule == "high_risk"


def test_guardian_warns_when_radar_abstained(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    with SessionLocal() as s:
        ar = _mk_arena(
            s, tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_verdict="fixed", winner_risk_band=None, winner_risk_score=None,
        )
        repo = s.get(Repository, rid)
        out = ReleaseGuardian(s).decide(
            repository=repo, release_ref="v1", commit_sha="d" * 40, arena=ar,
        )
    assert out.decision == "warn"
    assert out.rule == "no_risk_signal"


def test_guardian_passes_on_low_risk_fixed(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    with SessionLocal() as s:
        ar = _mk_arena(
            s, tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_verdict="fixed", winner_risk_band="low", winner_risk_score=12.0,
        )
        repo = s.get(Repository, rid)
        out = ReleaseGuardian(s).decide(
            repository=repo, release_ref="v1", commit_sha="e" * 40, arena=ar,
        )
    assert out.decision == "pass"
    assert out.rule == "pass"


def test_guardian_refuses_cross_repo_arena(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    with SessionLocal() as s:
        # An arena that points at a DIFFERENT repo (same tenant) must
        # not be accepted by the guardian.
        other_repo = Repository(
            tenant_id=tid, slug=f"o-{uuid4().hex[:6]}", display_name="other",
            url="https://example.com/other.git", default_branch="main",
            status="registered",
        )
        s.add(other_repo); s.commit(); s.refresh(other_repo)
        ar = _mk_arena(
            s, tenant_id=tid, repository_id=other_repo.id, investigation_id=invid,
            winner_verdict="fixed", winner_risk_band="low", winner_risk_score=10.0,
        )
        repo = s.get(Repository, rid)
        with pytest.raises(ValueError, match="does not belong"):
            ReleaseGuardian(s).decide(
                repository=repo, release_ref="v1", commit_sha="f" * 40, arena=ar,
            )


# ---- integration: HTTP ----


def test_create_release_decision_route(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    with SessionLocal() as s:
        ar = _mk_arena(
            s, tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_verdict="fixed", winner_risk_band="low", winner_risk_score=15.0,
        )
        ar_id = ar.id

    client = TestClient(app)
    r = client.post(
        f"/repositories/{rid}/release-decisions",
        headers=_auth(tid),
        json={
            "release_ref": "refs/heads/main",
            "commit_sha": "1234567890abcdef1234567890abcdef12345678",
            "arena_run_id": str(ar_id),
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["decision"] == "pass"
    assert body["commit_sha"] == "1234567890abcdef1234567890abcdef12345678"
    assert body["evidence"]["arena_id"] == str(ar_id)

    # And the listing endpoint sees it.
    r2 = client.get(f"/repositories/{rid}/release-decisions", headers=_auth(tid))
    assert r2.status_code == 200
    decisions = r2.json()["decisions"]
    assert len(decisions) == 1
    assert decisions[0]["id"] == body["id"]


def test_create_release_decision_cross_tenant_404(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    other_tenant = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=other_tenant, slug=f"ot-{other_tenant.hex[:6]}", display_name="o"))
        s.commit()
    try:
        with SessionLocal() as s:
            ar = _mk_arena(
                s, tenant_id=tid, repository_id=rid, investigation_id=invid,
                winner_verdict="fixed", winner_risk_band="low", winner_risk_score=10.0,
            )
            ar_id = ar.id
        client = TestClient(app)
        # Tenant OTHER tries to post against tenant TID's repo id.
        r = client.post(
            f"/repositories/{rid}/release-decisions",
            headers=_auth(other_tenant),
            json={
                "release_ref": "x", "commit_sha": "a" * 40,
                "arena_run_id": str(ar_id),
            },
        )
        assert r.status_code == 404
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": other_tenant})


def test_create_release_decision_rejects_non_hex_sha(seeded_repo) -> None:
    tid, rid, invid = seeded_repo
    with SessionLocal() as s:
        ar = _mk_arena(
            s, tenant_id=tid, repository_id=rid, investigation_id=invid,
            winner_verdict="fixed", winner_risk_band="low", winner_risk_score=10.0,
        )
        ar_id = ar.id
    client = TestClient(app)
    r = client.post(
        f"/repositories/{rid}/release-decisions",
        headers=_auth(tid),
        json={
            "release_ref": "v1",
            "commit_sha": "zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz",
            "arena_run_id": str(ar_id),
        },
    )
    assert r.status_code == 422
