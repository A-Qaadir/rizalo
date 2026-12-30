# ADR-0004 — Engineering memory retrieval

- **Status:** Accepted (Phase 2).
- **Date:** 2026-12-30

## Context

Engineering Memory (Module J) stores incidents, repairs, decisions, observations. Retrieval needs to surface *relevant* past records for a new investigation. Two options: PostgreSQL full-text search (`tsvector` + `GIN`), or embeddings in `pgvector`. Embeddings cost tokens per write, add a provider dependency, and require versioning; full-text search is free, deterministic, and good at exact terms.

## Decision

**Default: PostgreSQL full-text search.** Introduce `pgvector` embeddings **only after RQ4** shows measurable improvement over full-text on a held-out set.

Design choices:

- `engineering_memory` carries a generated `tsv` column (`to_tsvector('english', title || ' ' || body)`) with a `GIN` index from day 1.
- A nullable `embedding vector(1024)` column is added later behind a feature flag if the RQ4 evaluation supports it.
- Memory records are **marked untrusted** when inserted into prompts (see `docs/security/prompt-injection.md`).

## Alternatives considered

| Option | Why not (yet) |
| --- | --- |
| Hybrid lexical + vector from day 1 | Pays the vector cost before the win is proven. |
| External vector DB (Weaviate, Qdrant, Pinecone) | A second datastore; not needed when `pgvector` suffices. |

## Consequences

- RQ4 experiments are first-class blockers for the embedding rollout; see `research/research-questions/RQ4.md`.
- If `pgvector` is enabled, embedding model + version becomes part of the memory record (for reproducibility).

## Reversibility

The embedding column is additive. Turning it off is a feature-flag flip; drop the column in a later migration.
