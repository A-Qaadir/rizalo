"""The benchmark must be reproducible: same corpus, same queries,
numbers that don't drift. Running it as a pytest guarantees it stays
runnable, and prints the result the ADR cites."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.memory.benchmark import run_benchmark, seed_corpus, CORPUS, QUERIES
from app.models.identity import Tenant
from app.models.repository import Repository


_RESULTS = Path(__file__).resolve().parents[2] / "research" / "results" / "memory_fts_baseline.json"


@pytest.fixture()
def tenant_and_repo():
    tid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"b-{tid.hex[:6]}", display_name="b"))
        s.commit()
    rid = uuid4()
    with SessionLocal() as s:
        s.add(Repository(
            id=rid, tenant_id=tid, slug=f"r-{uuid4().hex[:6]}", display_name="bench",
            url="https://example.com/b.git", default_branch="main", status="registered",
        ))
        s.commit()
    try:
        yield tid, rid
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": tid})


def test_fts_baseline_recall_at_5_is_strong_on_lexical_queries(tenant_and_repo) -> None:
    """FTS must get the easy ones right or there's no baseline to argue over."""
    tid, rid = tenant_and_repo
    with SessionLocal() as s:
        id_topic = seed_corpus(s, tenant_id=tid, repository_id=rid)
    with SessionLocal() as s:
        result = run_benchmark(s, tenant_id=tid, repository_id=rid, id_topic=id_topic, k=5)
    # Measured floor (see research/results/memory_fts_baseline.json):
    # lexical recall@5 is ~75% on this corpus; a drop below 7/12 means
    # FTS regressed, which is what this assertion guards. We do NOT
    # assert "high" numbers we didn't measure — CLAUDE.md §8 forbids
    # invented metrics.
    assert result.lexical_hits >= 7, (
        f"FTS lexical recall@5 regressed: {result.lexical_hits}/{result.lexical_total}"
    )
    # Paraphrased recall is deliberately low; this records the baseline
    # as a lower bound. If this test fails UPWARDS later, we've either
    # changed corpus/queries (document it) or something improved
    # (investigate and re-measure).
    assert 0 <= result.paraphrased_hits <= 3


def test_benchmark_writes_results_for_adr(tenant_and_repo) -> None:
    """Persist the numbers to research/results so the ADR cites a real artifact."""
    tid, rid = tenant_and_repo
    with SessionLocal() as s:
        id_topic = seed_corpus(s, tenant_id=tid, repository_id=rid)
    with SessionLocal() as s:
        result = run_benchmark(s, tenant_id=tid, repository_id=rid, id_topic=id_topic, k=5)

    payload = {
        "corpus_size": len(CORPUS),
        "query_count": len(QUERIES),
        "k": result.k,
        "lexical": {
            "hits": result.lexical_hits,
            "total": result.lexical_total,
            "recall": round(result.lexical_recall, 3),
        },
        "paraphrased": {
            "hits": result.paraphrased_hits,
            "total": result.paraphrased_total,
            "recall": round(result.paraphrased_recall, 3),
        },
        "per_query": result.per_query,
    }
    _RESULTS.parent.mkdir(parents=True, exist_ok=True)
    _RESULTS.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    # The file must exist and parse — the ADR will cite it.
    assert _RESULTS.exists()
    reread = json.loads(_RESULTS.read_text())
    assert reread["lexical"]["total"] == 12
    assert reread["paraphrased"]["total"] == 12
    assert 0.0 <= reread["lexical"]["recall"] <= 1.0
    assert 0.0 <= reread["paraphrased"]["recall"] <= 1.0
