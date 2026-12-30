"""Correlate a failing test with runtime spans.

A test's traceback or failure message sometimes carries the OTel
``trace_id`` of the request that triggered the failure (either because
the test prints `otel.span.trace_id` on failure, or because the
application under test wrote the active trace id to a log line pytest
captured). When it does, we can join against the span table and give
the investigator real runtime evidence: which service failed, what the
status message was, and which downstream span errored.

This module is read-only and deterministic; no AI calls here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.runtime import RuntimeSpan
from app.models.testing import TestResult

# OTel trace ids are 32 hex chars. We only match them when a marker is
# adjacent — otherwise ANY 32-char hex token (MD5, etc.) would trigger
# a wasted span lookup. Accepted markers (case-insensitive, within 16
# chars of the id on either side): "trace", "traceparent", "otel".
_TRACE_ID_RE = re.compile(
    r"(?i)"
    r"(?:(?:trace[_\s\-]?id|traceparent|otel[^\n]{0,16}trace|otel)"
    r"[^\n]{0,16}?([0-9a-fA-F]{32})"
    r"|"
    r"([0-9a-fA-F]{32})[^\n]{0,16}?(?:trace[_\s\-]?id|traceparent))"
)


@dataclass(frozen=True)
class CorrelatedSpan:
    span_id: str
    trace_id: str
    service_name: str | None
    name: str
    status_code: str
    status_message: str | None


def extract_trace_ids(text: str) -> list[str]:
    """Return every 32-hex trace_id in `text` that sits next to a
    `trace`/`traceparent`/`otel` marker. Lowercased, deduped, first-seen
    order. Bare 32-hex tokens (MD5 etc.) are ignored to avoid wasted
    span-table lookups."""
    seen: dict[str, None] = {}
    for m in _TRACE_ID_RE.finditer(text or ""):
        tid = (m.group(1) or m.group(2) or "").lower()
        if tid:
            seen.setdefault(tid, None)
    return list(seen.keys())


def correlate(
    session: Session,
    failing: TestResult,
    *,
    tenant_id: UUID,
    repository_id: UUID,
    max_per_trace: int = 5,
) -> list[CorrelatedSpan]:
    """Given a failing TestResult, look at its message + traceback for
    any trace_id, and return the error-status spans in those traces
    (plus the root if nothing errored). Bounded per trace so a wide trace
    doesn't dominate the evidence list."""
    haystack = f"{failing.message or ''}\n{failing.traceback or ''}"
    trace_ids = extract_trace_ids(haystack)
    if not trace_ids:
        return []

    out: list[CorrelatedSpan] = []
    for tid in trace_ids:
        # Prefer ERROR spans; fall back to the root (parent_span_id is empty).
        rows = (
            session.execute(
                select(RuntimeSpan)
                .where(
                    RuntimeSpan.tenant_id == tenant_id,
                    RuntimeSpan.repository_id == repository_id,
                    RuntimeSpan.trace_id == tid,
                )
                .order_by(
                    # ERROR first, then by start time.
                    (RuntimeSpan.status_code != "ERROR"),
                    RuntimeSpan.start_unix_nano,
                )
                .limit(max_per_trace)
            )
            .scalars()
            .all()
        )
        for r in rows:
            out.append(
                CorrelatedSpan(
                    span_id=r.span_id,
                    trace_id=r.trace_id,
                    service_name=r.service_name,
                    name=r.name,
                    status_code=r.status_code,
                    status_message=r.status_message,
                )
            )
    return out
