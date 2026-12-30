"""Scrub OTel span attributes before they enter long-term storage.

CLAUDE.md \u00a75: "No secrets in logs or reports." OTel SDKs often capture
headers, URLs with query strings, and inline SQL \u2014 any of which can
carry credentials or PII. We want the operational signal (which route,
which service, which error) without storing the secret.

Strategy:
- Key allowlist: safe keys pass through untouched (http.route,
  http.status_code, db.system, exception.type, \u2026).
- Key denylist: dangerous keys are dropped entirely (auth headers,
  cookies, raw request/response bodies, db.statement, user.email, \u2026).
- Value scrubbers: for keys that are useful BUT may contain secrets
  (http.url, db.connection_string), we redact query strings and
  password-in-URL segments while keeping the host + path.
- Everything else: value truncated to 1 KB and kept, since there is no
  universal enumerator of what a user's SDK may emit.

This runs on EVERY attribute value before storage, including resource
attributes and event attributes. Original (untouched) values never
leave the request handler.
"""

from __future__ import annotations

import re
from typing import Any

# Keys we drop outright. Any attribute whose key EQUALS one of these or
# starts with one of the dotted prefixes is removed before storage.
_DENYLIST_EXACT = frozenset(
    {
        "db.statement",
        "db.parameters",
        "db.connection_string",
        "messaging.message.body",
        "faas.document.body",
        "user.email",
        "user.phone",
        "user.name",
        "enduser.id",
        "enduser.email",
        "code.stacktrace",  # may contain local filesystem paths with usernames
    }
)
_DENYLIST_PREFIXES = (
    "http.request.header.",
    "http.response.header.",
    "rpc.request.metadata.",
    "rpc.response.metadata.",
    # Common custom span attributes for request/response bodies.
    "http.request.body",
    "http.response.body",
    "graphql.operation.document",  # the raw query often carries variables
)

# URL query strings and `user:password@` prefixes get scrubbed.
_URL_USERINFO_RE = re.compile(r"(^[a-z][a-z0-9+\-.]*://)[^/@\s]+:[^@\s]+@")
_URL_QUERY_RE = re.compile(r"\?[^\s#]+")

_URL_KEYS = frozenset({"http.url", "http.target", "url.full", "url.query", "db.connection_string"})

# Values are hard-capped to this many chars before storage, so an
# over-eager SDK can't blow up the row.
_MAX_VALUE_CHARS = 1024

# Pattern-based scrubber for bearer-ish tokens that leak through
# attribute values we otherwise keep (service names, error messages).
_TOKEN_RE = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._\-]{8,}|"
    r"sk-[A-Za-z0-9_\-]{10,}|"
    r"aws_[A-Z0-9_]*key[A-Z0-9_]*=[A-Za-z0-9/+=]{10,}|"
    r"ghp_[A-Za-z0-9]{20,})"
)


def redact_attributes(attrs: dict[str, Any]) -> dict[str, Any]:
    """Return a new dict with denylisted keys dropped and remaining values
    scrubbed. The input dict is not mutated."""
    out: dict[str, Any] = {}
    for key, value in attrs.items():
        if _is_denied(key):
            continue
        out[key] = _scrub_value(key, value)
    return out


def scrub_scalar(value: Any) -> Any:
    """Public wrapper over the value scrubber for scalar fields that have
    no attribute key of their own (e.g. a span's status_message).
    Equivalent to running the attribute scrubber with no URL-key context:
    bearer-token / sk-… / ghp_… patterns are redacted, length is capped,
    but URL userinfo/query scrubbing is NOT applied (no key name to
    decide on)."""
    return _scrub_value("", value)


def redact_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Walk each event's attributes too; events often carry exception
    details that include stack traces or user input."""
    cleaned: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        new_ev = dict(ev)
        inner = ev.get("attributes")
        if isinstance(inner, dict):
            new_ev["attributes"] = redact_attributes(inner)
        cleaned.append(new_ev)
    return cleaned


def _is_denied(key: str) -> bool:
    if key in _DENYLIST_EXACT:
        return True
    return any(key.startswith(p) for p in _DENYLIST_PREFIXES)


def _scrub_value(key: str, value: Any) -> Any:
    if isinstance(value, str):
        v = value
        if key in _URL_KEYS:
            v = _URL_USERINFO_RE.sub(r"\1[REDACTED]@", v)
            v = _URL_QUERY_RE.sub("?[REDACTED]", v)
        v = _TOKEN_RE.sub("[REDACTED]", v)
        if len(v) > _MAX_VALUE_CHARS:
            v = v[:_MAX_VALUE_CHARS] + "\u2026"
        return v
    if isinstance(value, list):
        return [_scrub_value(key, v) for v in value]
    return value
