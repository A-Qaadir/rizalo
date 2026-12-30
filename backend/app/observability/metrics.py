"""Prometheus metrics registry.

Rule of thumb: one metric per durable state change the platform
makes, plus HTTP request counters and latency. Cardinality is kept
low on purpose — no per-tenant labels, no per-commit labels. Those
belong in logs (query-able) not in metrics (always-emitted).

Phase 8 observability dashboards read from `/metrics`; the labels
here are the ones the ADR-0004 trigger (keyword-miss rate over 4
weeks) needs to be measurable without touching the DB.
"""

from __future__ import annotations

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

# A dedicated registry (not the default) so the test suite can reset
# cleanly between tests without wiping unrelated metrics the runtime
# may have created.
registry = CollectorRegistry()


http_requests_total = Counter(
    "rizalo_http_requests_total",
    "HTTP requests, by method/path-template/status.",
    ["method", "path", "status"],
    registry=registry,
)

http_request_duration_seconds = Histogram(
    "rizalo_http_request_duration_seconds",
    "HTTP request wall-time, by method/path-template.",
    ["method", "path"],
    # Buckets tuned for a request mix that spans sub-10ms reads and
    # ~1s span-ingest writes. Adjust once production latencies land.
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    registry=registry,
)


rate_limit_hits_total = Counter(
    "rizalo_rate_limit_hits_total",
    "Requests that tripped a rate limit (429 was returned).",
    ["route"],
    registry=registry,
)


release_decisions_total = Counter(
    "rizalo_release_decisions_total",
    "Release Guardian decisions emitted, by outcome and rule.",
    ["decision", "rule"],
    registry=registry,
)


arena_runs_total = Counter(
    "rizalo_arena_runs_total",
    "Repair Arena runs completed, by status (completed/no_winner/error).",
    ["status"],
    registry=registry,
)


span_ingest_rows_total = Counter(
    "rizalo_span_ingest_rows_total",
    "OTLP span rows accepted after redaction.",
    registry=registry,
)


memory_search_queries_total = Counter(
    "rizalo_memory_search_queries_total",
    "Memory retrieval queries, labelled by whether any top-5 hit matched "
    "a keyword in the query. Drives the ADR-0004 pgvector trigger.",
    ["keyword_match"],  # "yes" / "no"
    registry=registry,
)


def render_metrics() -> tuple[bytes, str]:
    """Return (payload, content-type) for the /metrics endpoint."""
    return generate_latest(registry), CONTENT_TYPE_LATEST


def _reset_for_tests() -> None:
    """Zero every counter/histogram in this registry so tests don't
    leak increments into one another. Not part of the production
    surface."""
    for collector in list(registry._collector_to_names):  # noqa: SLF001
        try:
            collector._metrics.clear()  # noqa: SLF001 — Counter/Histogram children
        except AttributeError:
            pass
