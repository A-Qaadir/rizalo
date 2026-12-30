# ADR-0003 — Graph store: switchover criteria

- **Status:** Accepted (Phase 2).
- **Date:** 2026-12-30

## Context

RIZALO's Software Intelligence Graph (Module B) is backed by PostgreSQL + indexed `code_symbols` / `code_relationships` tables in Phase 5. Dedicated graph databases (Neo4j, Dgraph, FalkorDB) offer first-class traversal, but introduce operational cost, a second query language, and a new consistency surface. We would rather defer that until a concrete need demands it.

## Decision

Stay on PostgreSQL for Modules A, B, E, I, J. Switch to a dedicated graph DB only when **all** of the following trigger together:

1. A real-world workload against a corpus with ≥ 500k symbols and ≥ 2M edges shows PG p95 traversal latency > 500 ms despite tuned indexes and materialised paths.
2. Query shape increasingly needs recursive patterns beyond what SQL recursive CTEs express cleanly (3+ hops, variable depth, path constraints).
3. Business reasoning / operational capacity exists to run a second datastore.

Until then, PG is the graph store.

## Alternatives considered

| Option | Why not |
| --- | --- |
| Neo4j Community/Enterprise | License + operational cost; not needed at Phase 5 scale. |
| FalkorDB | Interesting; too early for production bet. |
| Build on top of Apache AGE (PG extension) | Avoids a second service, but pulls another query language into training. Revisit if criteria 1+2 are met and criterion 3 not. |

## Consequences

- Schema in `docs/database/schema-v0.md` stays authoritative.
- Impact-analysis queries in Module B are written as either recursive CTEs or precomputed materialised views, not Cypher.
- A dedicated performance benchmark fixture is added in Phase 7 so the switchover decision has data behind it.

## Reversibility

Easy to add a graph DB later as a derived store. Harder to remove once teams depend on its query language.
