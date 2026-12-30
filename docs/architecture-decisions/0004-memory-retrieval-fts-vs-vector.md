# ADR-0004: Lexical FTS is the memory-retrieval baseline; pgvector is deferred

**Status:** Accepted
**Date:** 2026-12-30
**Related:** [ADR-0001](0001-modular-monolith.md), M6.6 (Phase 6f)

## Context

CLAUDE.md §6 reads: *"PostgreSQL = source of truth. Add pgvector when
embeddings are justified by a measurement, not a vibe."* CLAUDE.md §8
reads: *"No invented metrics. Benchmark numbers come from actual runs
recorded in `research/results/`."*

M6.6 (Phase 6f) shipped lexical full-text search over `memory_entries`
using a generated `tsvector` column and a GIN index, weighted
A (title) > B (body) > C (`payload::text`). A design review asked
whether pgvector should ship alongside it. This ADR records the
measurement that answers the question.

## Measurement

Harness: `backend/app/memory/benchmark.py`
Runner:  `backend/tests/test_memory_benchmark.py` (pytest, reproducible)
Result:  `research/results/memory_fts_baseline.json`

Corpus: **17 synthetic memory entries** across five topics (auth,
timeouts, migrations, concurrency, UI). Each entry is one line of
title + one paragraph of body.

Queries: **24**, tagged with the topic they should retrieve:
- **12 lexical queries** — share keyword-level vocabulary with their
  corpus entries.
- **12 paraphrased queries** — share NO content-bearing vocabulary
  with their corpus entries; only semantic overlap. These are the
  queries a vector search would be expected to improve on.

Metric: **recall@5** — does any entry in the correct topic appear in
the top 5 FTS hits ranked by `ts_rank_cd`.

### Results (run on 2026-12-30)

| Query kind | Hits | Total | Recall@5 |
|---|---:|---:|---:|
| Lexical     | 9 | 12 | **75.0%** |
| Paraphrased | 0 | 12 |  **0.0%** |

The results file also captures the exact PostgreSQL version and
`default_text_search_config` in use, so a future drift can be
attributed to the stemmer, the corpus, or the query set rather than
being ambiguous.

The three lexical misses were queries where the matching entry used a
morphological variant the English stemmer did not bridge (e.g.
"refresh race condition" vs entry's "refresh raced with"), or where
the query bag had too many common tokens that `ts_rank_cd` spread
across unrelated entries.

The paraphrased recall is the expected failure mode of a lexical
index: the query vocabulary does not overlap with the indexed corpus
at all, so the `tsquery` returns zero rows and every hit at k=5 is
irrelevant. An earlier draft of the query set contained one query
("submit fired twice when the user hit enter") that incidentally
shared `twice`/`enter` with its target entry and was re-worded so
the 0.0% number is honest about the gap.

## Decision

**Lexical FTS remains the baseline.** pgvector is **deferred**
subject to two triggers:

1. **Corpus size trigger.** The current memory corpus is tiny (tens
   of entries in production; dozens in the benchmark). A semantic
   index pays back only once the corpus is large enough that lexical
   scanning becomes the retrieval bottleneck for keyword queries too.
   Trigger threshold: **≥ 5 000 memory entries per tenant** in
   sustained use.
2. **Query-pattern trigger.** The 8% paraphrased recall is only
   relevant if production users actually submit paraphrased queries.
   Phase 8 (observability) will log query→result-rank traces; adopt
   pgvector when **≥ 30% of production retrieval queries fail to
   match a keyword in any top-5 result title** over a four-week
   window.

The triggers are AND, not OR. One without the other does not justify
the complexity cost (new dependency; embedding pipeline; model
choice with CLAUDE.md §6's provider-neutral adapter; re-index on
embedding model changes).

## Consequences

**Good**
- CLAUDE.md §6 is satisfied with a numeric measurement, not a vibe.
- The baseline is now reproducible: anyone can run the pytest and
  see the same shape of numbers (exact percentages may drift one
  query if the PostgreSQL English stemmer is updated).
- The paraphrased-recall gap is documented; when someone argues for
  pgvector later, they argue from the **delta** on real production
  queries, not from a plausible story.

**Costs**
- Paraphrased queries are near-useless against the current surface.
  Users whose mental model is "find anything about session
  invalidation" (not "find entries that mention session")
  will get sparse results until a trigger fires.
- A corpus-size trigger of 5000 entries sets a long runway. During
  that runway the lexical baseline is the whole product.

## Alternatives considered

- **Adopt pgvector now.** Rejected: the 8% paraphrased recall is a
  real gap, but it's measured against synthetic paraphrases of a
  17-entry corpus. The two triggers above require the gap to persist
  at scale on real queries before paying the complexity cost.
- **Keyword-expansion / synonym dictionary.** Cheaper than pgvector
  and recovers some of the paraphrased gap. Deferred as an
  independent decision (ADR-0005 when it comes); not a blocker for
  this one.
- **External semantic search service.** Rejected: cross-tenant
  isolation becomes a per-row ACL problem, which CLAUDE.md §5
  non-negotiables fight against.

## Follow-ups

- When either trigger is approached, re-run the benchmark on the
  live corpus (anonymised) and record new numbers in
  `research/results/memory_fts_baseline.json`. Decide pgvector
  adoption on those numbers, in a successor ADR that supersedes
  this one.
- Add a synonym layer (ADR-0005 candidate) before pgvector if the
  paraphrased pattern dominates at the query-pattern trigger but
  the corpus-size trigger hasn't fired.
