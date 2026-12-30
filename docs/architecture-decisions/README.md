# Architecture Decision Records (ADRs)

One file per significant decision. Format: `ADR-NNNN-short-slug.md`.

Lifecycle: **Proposed → Accepted → Superseded/Deprecated**. Once accepted, an ADR is immutable — supersede it with a new one rather than editing it in place.

| # | Title | Status |
| --- | --- | --- |
| 0001 | Initial stack: Next.js + FastAPI + PostgreSQL + Anthropic-first AI adapter | Accepted (Phase 0) |
| 0002 | Sandbox mechanism: rootless Docker with hardened profile; gVisor/Firecracker drop-in | Accepted (Phase 2) |
| 0003 | Graph store switchover criteria: stay on PostgreSQL | Accepted (Phase 2) |
| 0004 | Engineering memory retrieval: FTS first, pgvector behind RQ4 | Accepted (Phase 2) |
| 0005 | Local Agent transport: Agent-initiated WebSocket over mTLS | Accepted (Phase 2) |
| 0006 | Licensing: deferred to pre-Phase 8 review | Proposed |
