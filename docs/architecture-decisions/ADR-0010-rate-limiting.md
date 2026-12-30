# ADR-0010 — Per-tenant rate limiting; fail-open on backend outage

- **Status:** Accepted (Phase 7e).
- **Date:** 2026-12-30

## Context

A noisy tenant — or a compromised ingest key — can trivially overwhelm the write-heavy paths (release decisions, OTLP span ingest) and burn shared database capacity for everyone else. We need a limiter in front of those paths before public release.

Two topology questions had to be settled:

1. Does the limiter run in-process or against a shared store?
2. When the shared store is unreachable, does the limiter fail open (let traffic through) or fail closed (refuse everything)?

## Decision

A `Limiter` protocol with two implementations, one selected per deployment:

- `InMemoryLimiter` — thread-safe token bucket. Default for dev and single-replica installs.
- `RedisLimiter` — fixed-window counter via `INCR` + `EXPIRE`. Shared across replicas and survives a replica restart. The known trade-off is edge spikes at window boundaries, accepted in exchange for atomic-by-default primitives (no Lua script required).

Both **fail open** on backend outages: a limiter failure is logged at `warning` and the request is allowed through.

Keys:

- Principal-authenticated routes: `tenant:<id>:<route>`.
- Ingest routes (bearer-key, not principal): `otlp:<ingest_key_id>`, keyed by the ingest key id so one noisy key doesn't crowd out its siblings.

429 responses carry `Retry-After`, `X-RateLimit-Limit`, and `X-RateLimit-Remaining`. The uniform error envelope (ADR-0012 cross-link) was fixed to propagate these headers.

## Why fail open

A rate limiter is a quality-of-service tool, not a security boundary. When Redis is down:

- Fail closed → every tenant gets 503s until Redis recovers. The limiter has caused an outage larger than the problem it was designed to prevent.
- Fail open → requests proceed at normal rates; the monitoring signal (`rate_limit_backend_failed` log, no rate-limit metrics) catches it.

Security-sensitive paths are protected by **authentication** (ADR-0009) and tenant isolation (ADR-0011), not by the rate limiter. Losing the limiter does not lose the perimeter.

## Consequences

**Positive**
- Simple to operate; one shared store, atomic primitives.
- Known edge-spike behaviour is accepted and documented.
- Backend outage degrades to "briefly over-permissive" instead of "outage".

**Negative**
- Edge spikes at window boundaries (a client can burst up to 2× the limit at a boundary). Acceptable for current thresholds (60/min decisions, 600/min OTLP); revisit if we add a sub-second window.
- Fail-open hides a Redis outage from users at the limiter layer. Surfaced by the `rate_limit_backend_failed` log + the Prometheus `rizalo_rate_limit_hits_total` counter going flat.
