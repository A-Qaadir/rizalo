"""Phase 6f — Memory retrieval: FTS ranking + filters + tenant isolation."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import app
from app.memory.retrieve import MemoryRetriever
from app.models.identity import Tenant
from app.models.repair import MemoryEntry
from app.models.repository import Repository


def _auth(tenant_id: UUID) -> dict:
    return {"X-Dev-Tenant": str(tenant_id)}


@pytest.fixture()
def tenant_a_b_with_entries():
    a = uuid4()
    b = uuid4()
    with SessionLocal() as s:
        s.add_all([
            Tenant(id=a, slug=f"m-{a.hex[:6]}", display_name="A"),
            Tenant(id=b, slug=f"m-{b.hex[:6]}", display_name="B"),
        ])
        s.commit()
    with SessionLocal() as s:
        ra = Repository(
            tenant_id=a, slug=f"r-{uuid4().hex[:6]}", display_name="A repo",
            url="https://example.com/a.git", default_branch="main", status="registered",
        )
        rb = Repository(
            tenant_id=b, slug=f"r-{uuid4().hex[:6]}", display_name="B repo",
            url="https://example.com/b.git", default_branch="main", status="registered",
        )
        s.add_all([ra, rb]); s.commit(); s.refresh(ra); s.refresh(rb)
        ra_id, rb_id = ra.id, rb.id
    with SessionLocal() as s:
        # Seed memory entries on repo A with varied kinds and verdicts.
        s.add_all([
            MemoryEntry(
                tenant_id=a, repository_id=ra_id, kind="repair_outcome",
                title="manual repair · fixed · swapped operands in subtract()",
                body="patched src/calc.py; the operand-order bug is resolved.",
                payload={"verdict": "fixed", "repair_source": "manual"},
            ),
            MemoryEntry(
                tenant_id=a, repository_id=ra_id, kind="repair_outcome",
                title="ai repair · regressed · timeout handling in server.py",
                body="patch to server.py introduced a new regression in the request path.",
                payload={"verdict": "regressed", "repair_source": "ai"},
            ),
            MemoryEntry(
                tenant_id=a, repository_id=ra_id, kind="note",
                title="design decision: use psycopg3",
                body="we picked psycopg3 over asyncpg for simplicity.",
                payload={},
            ),
        ])
        # One entry on repo B to prove tenant isolation.
        s.add(MemoryEntry(
            tenant_id=b, repository_id=rb_id, kind="repair_outcome",
            title="A tenant's bug surface",
            body="should never show up when searching as tenant A.",
            payload={"verdict": "fixed"},
        ))
        s.commit()
    try:
        yield a, ra_id, b, rb_id
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id IN (:a, :b)"), {"a": a, "b": b})


# ---- unit: retriever service ----


def test_retriever_fts_ranks_title_hits_above_body_hits(tenant_a_b_with_entries) -> None:
    a, ra, _, _ = tenant_a_b_with_entries
    with SessionLocal() as s:
        r = MemoryRetriever(s).search(
            tenant_id=a, repository_id=ra, query="subtract"
        )
    assert r
    # The entry that mentions "subtract" in the TITLE must rank ahead
    # of anything else; no other seed has that word.
    assert r[0].entry.title.startswith("manual repair")
    assert r[0].rank > 0.0


def test_retriever_filters_by_kind(tenant_a_b_with_entries) -> None:
    a, ra, _, _ = tenant_a_b_with_entries
    with SessionLocal() as s:
        notes = MemoryRetriever(s).search(
            tenant_id=a, repository_id=ra, kind="note"
        )
    assert len(notes) == 1
    assert notes[0].entry.kind == "note"


def test_retriever_filters_by_verdict(tenant_a_b_with_entries) -> None:
    a, ra, _, _ = tenant_a_b_with_entries
    with SessionLocal() as s:
        regressed = MemoryRetriever(s).search(
            tenant_id=a, repository_id=ra, verdict="regressed"
        )
    assert len(regressed) == 1
    assert regressed[0].entry.payload["verdict"] == "regressed"


def test_retriever_no_query_returns_recent_entries(tenant_a_b_with_entries) -> None:
    a, ra, _, _ = tenant_a_b_with_entries
    with SessionLocal() as s:
        recent = MemoryRetriever(s).search(tenant_id=a, repository_id=ra)
    assert len(recent) == 3
    # All ranks are zero when no FTS query was given.
    assert all(r.rank == 0.0 for r in recent)


def test_retriever_enforces_tenant_isolation(tenant_a_b_with_entries) -> None:
    a, ra, b, rb = tenant_a_b_with_entries
    with SessionLocal() as s:
        # Tenant A searching their own repo must not see tenant B's row.
        r = MemoryRetriever(s).search(tenant_id=a, repository_id=ra, query="bug")
        titles = [h.entry.title for h in r]
        assert all("A tenant's bug surface" not in t for t in titles)

        # A searching B's repo id with their own tenant_id must see nothing
        # (the where clause requires both match).
        r = MemoryRetriever(s).search(tenant_id=a, repository_id=rb, query="bug")
        assert r == []


# ---- integration: HTTP route ----


def test_search_memory_route_returns_hits_with_rank(tenant_a_b_with_entries) -> None:
    a, ra, _, _ = tenant_a_b_with_entries
    client = TestClient(app)
    r = client.get(
        f"/repositories/{ra}/memory",
        params={"q": "subtract"},
        headers=_auth(a),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["query"] == "subtract"
    assert body["hits"]
    assert body["hits"][0]["title"].startswith("manual repair")
    assert body["hits"][0]["rank"] > 0


def test_search_memory_route_cross_tenant_returns_404(tenant_a_b_with_entries) -> None:
    a, ra, b, rb = tenant_a_b_with_entries
    client = TestClient(app)
    # Tenant A listing tenant B's repo by UUID — must be 404, never 403.
    r = client.get(f"/repositories/{rb}/memory", headers=_auth(a))
    assert r.status_code == 404


def test_search_memory_route_combines_filters(tenant_a_b_with_entries) -> None:
    a, ra, _, _ = tenant_a_b_with_entries
    client = TestClient(app)
    r = client.get(
        f"/repositories/{ra}/memory",
        params={"kind": "repair_outcome", "verdict": "fixed"},
        headers=_auth(a),
    )
    assert r.status_code == 200
    hits = r.json()["hits"]
    assert len(hits) == 1
    assert hits[0]["payload"]["verdict"] == "fixed"
