"""OTLP/HTTP JSON parser.

The OpenTelemetry OTLP spec defines an HTTP/JSON transport
(https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding) used
by most OTel SDKs when configured with the HTTP exporter. We accept
that encoding directly rather than taking a dependency on the full
opentelemetry-proto package: the subset of fields RIZALO cares about
fits in a few dozen lines and keeps our dependency surface narrow.

Only the "traces" signal is accepted here; metrics and logs are a later
milestone. An incoming request is a `TracesData` message containing a
list of `ResourceSpans`, each with its own resource attributes and a
list of `ScopeSpans`, each of which contains the actual `Span` entries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class OtlpParseError(ValueError):
    """Raised when the OTLP payload is malformed."""


_KIND_MAP = {
    0: "SPAN_KIND_UNSPECIFIED",
    1: "SPAN_KIND_INTERNAL",
    2: "SPAN_KIND_SERVER",
    3: "SPAN_KIND_CLIENT",
    4: "SPAN_KIND_PRODUCER",
    5: "SPAN_KIND_CONSUMER",
}
_STATUS_CODE_MAP = {
    0: "UNSET",
    1: "OK",
    2: "ERROR",
}


@dataclass(frozen=True)
class ParsedSpan:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    kind: str
    status_code: str
    status_message: str | None
    start_unix_nano: int
    end_unix_nano: int
    service_name: str | None
    resource: dict[str, Any] = field(default_factory=dict)
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)


def parse_otlp_traces(
    payload: dict[str, Any], *, max_spans: int | None = None
) -> list[ParsedSpan]:
    """Flatten an OTLP/JSON TracesData payload into a list of ParsedSpan.

    Tolerates both ``resourceSpans`` (camelCase, the standard) and the
    lowercase variants some SDKs emit. If ``max_spans`` is given, raises
    OtlpParseError as soon as the running count exceeds it \u2014 we never
    materialise a span list larger than the batch cap.
    """
    if not isinstance(payload, dict):
        raise OtlpParseError("OTLP payload must be a JSON object")

    resource_spans = payload.get("resourceSpans") or payload.get("resource_spans") or []
    if not isinstance(resource_spans, list):
        raise OtlpParseError("resourceSpans must be an array")

    out: list[ParsedSpan] = []
    for rs in resource_spans:
        if not isinstance(rs, dict):
            raise OtlpParseError("each resourceSpans entry must be an object")
        resource = _attrs_to_dict((rs.get("resource") or {}).get("attributes") or [])
        service_name = resource.get("service.name") if isinstance(resource.get("service.name"), str) else None

        scope_spans = rs.get("scopeSpans") or rs.get("scope_spans") or []
        if not isinstance(scope_spans, list):
            raise OtlpParseError("scopeSpans must be an array")

        for ss in scope_spans:
            if not isinstance(ss, dict):
                raise OtlpParseError("each scopeSpans entry must be an object")
            spans = ss.get("spans") or []
            if not isinstance(spans, list):
                raise OtlpParseError("spans must be an array")
            for s in spans:
                if max_spans is not None and len(out) >= max_spans:
                    raise OtlpParseError(
                        f"batch exceeds {max_spans} spans; split into smaller batches"
                    )
                out.append(_parse_span(s, resource=resource, service_name=service_name))
    return out


def _parse_span(s: Any, *, resource: dict[str, Any], service_name: str | None) -> ParsedSpan:
    if not isinstance(s, dict):
        raise OtlpParseError("each span must be an object")

    trace_id = _hex_id(s.get("traceId") or s.get("trace_id"), 32, "trace_id")
    span_id = _hex_id(s.get("spanId") or s.get("span_id"), 16, "span_id")
    parent_raw = s.get("parentSpanId") or s.get("parent_span_id") or None
    parent = _hex_id(parent_raw, 16, "parent_span_id", allow_empty=True) if parent_raw else None

    name = s.get("name")
    if not isinstance(name, str) or not name:
        raise OtlpParseError("span.name must be a non-empty string")

    kind_val = s.get("kind", 0)
    kind = _KIND_MAP.get(kind_val if isinstance(kind_val, int) else 0, "SPAN_KIND_UNSPECIFIED")

    status = s.get("status") or {}
    status_code = _STATUS_CODE_MAP.get(status.get("code", 0) if isinstance(status, dict) else 0, "UNSET")
    status_message = status.get("message") if isinstance(status, dict) else None
    if status_message is not None and not isinstance(status_message, str):
        status_message = str(status_message)

    try:
        start = int(s.get("startTimeUnixNano") or s.get("start_time_unix_nano") or 0)
        end = int(s.get("endTimeUnixNano") or s.get("end_time_unix_nano") or 0)
    except (TypeError, ValueError) as exc:
        raise OtlpParseError("span timestamps must be integers") from exc
    if start < 0 or end < 0:
        raise OtlpParseError("span timestamps must be non-negative")
    if end < start:
        raise OtlpParseError(
            f"span end ({end}) must be >= start ({start})"
        )

    attributes = _attrs_to_dict(s.get("attributes") or [])
    events = _parse_events(s.get("events") or [])

    return ParsedSpan(
        trace_id=trace_id,
        span_id=span_id,
        parent_span_id=parent,
        name=name,
        kind=kind,
        status_code=status_code,
        status_message=status_message,
        start_unix_nano=start,
        end_unix_nano=end,
        service_name=service_name,
        resource=resource,
        attributes=attributes,
        events=events,
    )


def _parse_events(events: Any) -> list[dict[str, Any]]:
    if not isinstance(events, list):
        return []
    out: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        try:
            ts = int(ev.get("timeUnixNano") or ev.get("time_unix_nano") or 0)
        except (TypeError, ValueError):
            ts = 0
        out.append(
            {
                "name": ev.get("name") or "",
                "time_unix_nano": ts,
                "attributes": _attrs_to_dict(ev.get("attributes") or []),
            }
        )
    return out


def _hex_id(raw: Any, expected_len: int, field_name: str, *, allow_empty: bool = False) -> str:
    """OTLP ids are base64-encoded bytes in the JSON encoding — but many
    SDKs emit raw hex. Accept both; emit hex."""
    if raw is None or raw == "":
        if allow_empty:
            return ""
        raise OtlpParseError(f"{field_name} is required")
    if not isinstance(raw, str):
        raise OtlpParseError(f"{field_name} must be a string")
    s = raw.strip()
    # Hex (fast path)
    if len(s) == expected_len and all(c in "0123456789abcdefABCDEF" for c in s):
        return s.lower()
    # base64 fallback
    import base64
    try:
        decoded = base64.b64decode(s, validate=True)
    except Exception as exc:
        raise OtlpParseError(f"{field_name} is neither hex nor base64") from exc
    if len(decoded) * 2 != expected_len:
        raise OtlpParseError(
            f"{field_name} has wrong length: got {len(decoded) * 2} hex chars, "
            f"expected {expected_len}"
        )
    return decoded.hex()


def _attrs_to_dict(attrs: Any) -> dict[str, Any]:
    """OTLP attributes are `[{key, value: {stringValue|intValue|...}}]`.
    Flatten to a plain dict."""
    out: dict[str, Any] = {}
    if not isinstance(attrs, list):
        return out
    for a in attrs:
        if not isinstance(a, dict):
            continue
        key = a.get("key")
        if not isinstance(key, str):
            continue
        value = a.get("value") or {}
        if not isinstance(value, dict):
            continue
        for k, v in value.items():
            if k in ("stringValue", "string_value"):
                out[key] = v
                break
            if k in ("intValue", "int_value"):
                try:
                    out[key] = int(v)
                except (TypeError, ValueError):
                    out[key] = v
                break
            if k in ("boolValue", "bool_value"):
                out[key] = bool(v)
                break
            if k in ("doubleValue", "double_value"):
                try:
                    out[key] = float(v)
                except (TypeError, ValueError):
                    out[key] = v
                break
            if k in ("arrayValue", "array_value"):
                arr = v.get("values") if isinstance(v, dict) else None
                if isinstance(arr, list):
                    out[key] = [
                        (list(x.values())[0] if isinstance(x, dict) and x else None)
                        for x in arr
                    ]
                break
    return out
