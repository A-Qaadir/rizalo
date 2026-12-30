# ADR-0011 — Observability cardinality rules

- **Status:** Accepted (Phase 7f).
- **Date:** 2026-12-30

## Context

Prometheus metrics that include high-cardinality labels (tenant id, user id, commit SHA, raw request path) blow up the time-series database the operator is paying for. A platform that is multi-tenant by design is one careless label away from an unbounded time series.

At the same time, some decisions genuinely need per-tenant visibility — for example, confirming that the ADR-0008 pgvector trigger (paraphrased-query miss rate > 30% over 4 weeks) is approaching the threshold.

## Decision

Two rules, enforced in code review and documented alongside each metric:

### Rule 1 — No tenant, user, or commit labels on Prometheus metrics.

Those identifiers belong in **logs**, which are query-able after the fact in a log store (Loki, CloudWatch, Datadog), not in **metrics**, which are always emitted.

### Rule 2 — HTTP route labels use the FastAPI route template, never the raw path.

`path="/repositories/{repository_id}/release-decisions"` has cardinality 1 regardless of tenant count.
`path="/repositories/abc-123/release-decisions"` has cardinality O(tenants × repositories).

The `MetricsMiddleware` enforces this by reading `request.scope["route"].path`, with the sentinel `"unmatched"` for paths that did not match any route.

### Rule 3 — Where a tenant-dependent signal is needed, derive a bounded label from it.

Example: ADR-0008 needs to know how often memory searches miss. The metric is `rizalo_memory_search_queries_total{keyword_match="yes"|"no"}` — two values, not millions. The signal is `no` ÷ (`yes` + `no`) over a 4-week window; the threshold is 30%. The tenant isn't labelled; if the signal trips, drill-down happens in logs.

## Consequences

**Positive**
- Metrics cost stays flat as tenants scale.
- Aggregated views (SLO latency, error-rate dashboards) stay useful because they're not fragmented per tenant.
- The ADR-0008 trigger is directly measurable with a two-cardinality counter.

**Negative**
- A per-tenant latency anomaly won't show up in Prometheus by default. The compensating control is structured logs with `tenant_id`, which are rich enough to answer "which tenant is slow" from the log store.
