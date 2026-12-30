"""Dedicated runner for the memory-retrieval FTS baseline.

Intentional, human-triggered: this is the ONLY path that overwrites
the committed `research/results/memory_fts_baseline.json` artifact.
ADR-0004 cites those numbers; silently overwriting them from a
plain `pytest` run would let the ADR drift out of sync with the
artifact. The pytest tests use `tmp_path` instead.

Usage:
  cd backend
  python scripts/run_memory_benchmark.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text as sql_text

# Add the backend root to sys.path so `app.*` imports work when run as a script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal, engine  # noqa: E402
from app.memory.benchmark import CORPUS, QUERIES, run_benchmark, seed_corpus  # noqa: E402
from app.models.identity import Tenant  # noqa: E402
from app.models.repository import Repository  # noqa: E402


_RESULTS = Path(__file__).resolve().parents[2] / "research" / "results" / "memory_fts_baseline.json"


def main() -> int:
    tid = uuid4()
    rid = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug=f"bench-{tid.hex[:6]}", display_name="bench"))
        s.commit()
    try:
        with SessionLocal() as s:
            s.add(Repository(
                id=rid, tenant_id=tid, slug=f"r-{uuid4().hex[:6]}",
                display_name="bench repo", url="https://example.com/b.git",
                default_branch="main", status="registered",
            ))
            s.commit()
            id_topic = seed_corpus(s, tenant_id=tid, repository_id=rid)
        with SessionLocal() as s:
            result = run_benchmark(
                s, tenant_id=tid, repository_id=rid, id_topic=id_topic, k=5,
            )

        # Pin stemmer + Postgres version so a future drift can be
        # attributed (stemmer vs corpus vs query-set change).
        with engine.connect() as conn:
            pg_version = conn.execute(sql_text("select version()")).scalar()
            tsconfig = conn.execute(
                sql_text("select current_setting('default_text_search_config')")
            ).scalar()

        payload = {
            "environment": {
                "postgres_version": pg_version,
                "default_text_search_config": tsconfig,
                "ts_dictionary_used": "english",
            },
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
        print(f"wrote {_RESULTS}")
        print(
            f"lexical: {result.lexical_hits}/{result.lexical_total} "
            f"= {result.lexical_recall:.1%}"
        )
        print(
            f"paraphrased: {result.paraphrased_hits}/{result.paraphrased_total} "
            f"= {result.paraphrased_recall:.1%}"
        )
    finally:
        with engine.begin() as conn:
            conn.execute(sql_text("DELETE FROM tenants WHERE id = :t"), {"t": tid})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
