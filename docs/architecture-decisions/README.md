# Architecture Decision Records (ADRs)

One file per significant decision. Format: `ADR-NNNN-short-slug.md`.

A decision belongs here when future readers, including other agents, will need to understand **why** the code looks the way it does. Taste belongs in CLAUDE.md; mechanics belong in code; trade-offs belong here.

## Index

| # | Title | Status | Phase |
|---|---|---|---|
| [0001](ADR-0001-initial-stack.md) | Initial stack (FastAPI + Postgres + Redis + Next.js) | Accepted | 0 |
| [0002](ADR-0002-sandbox-mechanism.md) | Rootless Docker as the sandbox mechanism | Accepted | 2 |
| [0003](ADR-0003-graph-store-switch-criteria.md) | Graph store — Postgres until measured need for a graph DB | Accepted | 2 |
| [0004](ADR-0004-memory-retrieval.md) | Engineering memory retrieval architecture | Accepted | 2 |
| [0005](ADR-0005-local-agent-transport.md) | Local Agent transport | Accepted | 2 |
| [0006](ADR-0006-licensing.md) | Licensing | Proposed (pre-v0.1) | 2 |
| [0007](ADR-0007-sandbox-hardening-tests.md) | Sandbox hardening invariants are test-asserted | Accepted | 7a |
| [0008](ADR-0008-memory-retrieval-fts-vs-vector.md) | Lexical FTS is the baseline; pgvector is deferred | Accepted | 7c |
| [0009](ADR-0009-bearer-token-auth.md) | Bearer-token authentication | Accepted | 7d |
| [0010](ADR-0010-rate-limiting.md) | Per-tenant rate limiting; fail-open on backend outage | Accepted | 7e |
| [0011](ADR-0011-observability-cardinality.md) | Observability cardinality rules | Accepted | 7f |
| [0012](ADR-0012-production-deployment.md) | Production deployment shape | Accepted | 8a |
| [0013](ADR-0013-oidc-adapter-design.md) | OIDC adapter design (implementation deferred on IdP choice) | Proposed | 9f |

## Writing an ADR

- One decision per file. If it needs two, write two.
- Lead with **Context** (the pressure that forced the decision), then **Decision** (what, not why yet), then **Consequences** (positive, negative, rejected alternatives).
- Prefer prose with small tables over a template. A reader should learn what changed and what was traded away in under five minutes.
- Status moves: `Proposed → Accepted → Superseded by ADR-NNNN`. A superseded ADR stays in the tree with a link to its successor.
- If the decision contradicts an earlier one, open the new ADR, mark it `Supersedes ADR-XXXX`, and update the superseded file's status line.

## Numbering

ADRs are numbered sequentially. The 0003/0004 collision from Phase 7's initial additions was resolved in Phase 8b by renaming to 0007 and 0008 (git-rename, history preserved).
