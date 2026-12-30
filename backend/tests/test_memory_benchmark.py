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
    # Paraphrased recall is 0/12 on the measured baseline; we allow a
    # small amount of drift (up to 2 hits) for stemmer updates, but a
    # larger increase means the query set has been contaminated with
    # lexical overlap OR something genuinely improved — both of which
    # mean re-run the dedicated script, re-measure, and update ADR-0004.
    assert 0 <= result.paraphrased_hits <= 2


def test_benchmark_serialises_cleanly(tenant_and_repo, tmp_path) -> None:
    """Round-trip the benchmark result through JSON into a temp file.

    This proves the serialisation shape is stable WITHOUT touching the
    committed `research/results/memory_fts_baseline.json`. The ADR-cited
    artifact is overwritten only by `backend/scripts/run_memory_benchmark.py`,
    which is run intentionally when the corpus or ADR is updated \u2014 see
    CLAUDE.md \u00a78 and ADR-0004.
    """
    tid, rid = tenant_and_repo
    with SessionLocal() as s:
        id_topic = seed_corpus(s, tenant_id=tid, repository_id=rid)
    with SessionLocal() as s:
        result = run_benchmark(s, tenant_id=tid, repository_id=rid, id_topic=id_topic, k=5)

    out = tmp_path / "result.json"
    out.write_text(json.dumps({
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
    }, indent=2) + "\n")

    reread = json.loads(out.read_text())
    assert reread["lexical"]["total"] == 12
    assert reread["paraphrased"]["total"] == 12
    assert 0.0 <= reread["lexical"]["recall"] <= 1.0
    assert 0.0 <= reread["paraphrased"]["recall"] <= 1.0
