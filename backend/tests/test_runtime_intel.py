"""Runtime intel: OTLP parsing + ingest-key auth + tenant isolation.

Covers the unit level for the OTLP/JSON parser (hex + base64 ids, nested
attribute values, missing fields) and the integration level for the
HTTP endpoints against the real FastAPI app (real DB, real routes).
"""

from __future__ import annotations

import base64
import json
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, engine
from app.main import app
from app.models.identity import Tenant
from app.models.repository import Repository
from app.models.runtime import RuntimeSpan
from app.runtime.otlp import OtlpParseError, parse_otlp_traces


# ---- unit: OTLP parser ----


def test_parse_accepts_hex_ids_and_flattens_attributes() -> None:
    payload = {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "orders"}},
                        {"key": "host.name", "value": {"stringValue": "pod-1"}},
                    ]
                },
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": "0af7651916cd43dd8448eb211c80319c",
                                "spanId": "b7ad6b7169203331",
                                "parentSpanId": "00f067aa0ba902b7",
                                "name": "GET /checkout",
                                "kind": 2,
                                "startTimeUnixNano": "1700000000000000000",
                                "endTimeUnixNano": "1700000000050000000",
                                "status": {"code": 2, "message": "boom"},
                                "attributes": [
                                    {"key": "http.status_code", "value": {"intValue": "500"}},
                                    {"key": "http.route", "value": {"stringValue": "/checkout"}},
                                    {"key": "retry", "value": {"boolValue": True}},
                                ],
                            }
                        ]
                    }
                ],
            }
        ]
    }
    spans = parse_otlp_traces(payload)
    assert len(spans) == 1
    s = spans[0]
    assert s.trace_id == "0af7651916cd43dd8448eb211c80319c"
    assert s.span_id == "b7ad6b7169203331"
    assert s.parent_span_id == "00f067aa0ba902b7"
    assert s.service_name == "orders"
    assert s.status_code == "ERROR"
    assert s.status_message == "boom"
    assert s.attributes == {
        "http.status_code": 500,
        "http.route": "/checkout",
        "retry": True,
    }
    assert s.start_unix_nano == 1700000000000000000
    assert s.end_unix_nano == 1700000000050000000


def test_parse_accepts_base64_ids_too() -> None:
    hex_trace = "0af7651916cd43dd8448eb211c80319c"
    hex_span = "b7ad6b7169203331"
    b64_trace = base64.b64encode(bytes.fromhex(hex_trace)).decode()
    b64_span = base64.b64encode(bytes.fromhex(hex_span)).decode()
    payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": []},
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": b64_trace,
                                "spanId": b64_span,
                                "name": "op",
                                "startTimeUnixNano": "1",
                                "endTimeUnixNano": "2",
                            }
                        ]
                    }
                ],
            }
        ]
    }
    spans = parse_otlp_traces(payload)
    assert spans[0].trace_id == hex_trace
    assert spans[0].span_id == hex_span


def test_parse_rejects_missing_trace_id() -> None:
    payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": []},
                "scopeSpans": [
                    {"spans": [{"spanId": "b7ad6b7169203331", "name": "x"}]}
                ],
            }
        ]
    }
    with pytest.raises(OtlpParseError, match="trace_id"):
        parse_otlp_traces(payload)


def test_parse_rejects_wrong_length_ids() -> None:
    payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": []},
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": "shortbase64==",
                                "spanId": "b7ad6b7169203331",
                                "name": "x",
                                "startTimeUnixNano": "1",
                                "endTimeUnixNano": "2",
                            }
                        ]
                    }
                ],
            }
        ]
    }
    with pytest.raises(OtlpParseError):
        parse_otlp_traces(payload)


# ---- integration: HTTP endpoints against real DB ----


@pytest.fixture()
def tenant_a_b():
    """Two tenants, one repo each. Yields (a_id, a_repo_id, b_id, b_repo_id)."""
    a = uuid4()
    b = uuid4()
    with SessionLocal() as s:
        s.add_all(
            [
                Tenant(id=a, slug=f"t-{a.hex[:8]}", display_name="A"),
                Tenant(id=b, slug=f"t-{b.hex[:8]}", display_name="B"),
            ]
        )
        s.commit()
    repo_a = repo_b = None
    with SessionLocal() as s:
        ra = Repository(
            tenant_id=a, slug=f"r-{uuid4().hex[:6]}", display_name="A repo",
            url="https://example.com/a.git", default_branch="main", status="registered",
        )
        rb = Repository(
            tenant_id=b, slug=f"r-{uuid4().hex[:6]}", display_name="B repo",
            url="https://example.com/b.git", default_branch="main", status="registered",
        )
        s.add_all([ra, rb])
        s.commit()
        s.refresh(ra); s.refresh(rb)
        repo_a, repo_b = ra.id, rb.id
    try:
        yield a, repo_a, b, repo_b
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id IN (:a, :b)"), {"a": a, "b": b})


def _auth(tenant_id: UUID) -> dict:
    # app.tenancy.get_principal reads X-Dev-Tenant in local/dev mode.
    return {"X-Dev-Tenant": str(tenant_id)}


def _otlp_payload(trace_id: str, span_name: str = "GET /x") -> dict:
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "test-svc"}},
                    ]
                },
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": trace_id,
                                "spanId": "b7ad6b7169203331",
                                "name": span_name,
                                "kind": 2,
                                "startTimeUnixNano": "1",
                                "endTimeUnixNano": "2",
                                "status": {"code": 1},
                            }
                        ]
                    }
                ],
            }
        ]
    }


def test_full_otlp_round_trip(tenant_a_b) -> None:
    a_tenant, a_repo, _, _ = tenant_a_b
    client = TestClient(app)

    # 1. Mint a key (tenant-authed).
    r = client.post(
        f"/repositories/{a_repo}/ingest-keys",
        json={"label": "prod"},
        headers=_auth(a_tenant),
    )
    assert r.status_code == 201, r.text
    key_payload = r.json()
    raw_key = key_payload["raw_key"]
    assert raw_key.startswith("rzlo_")

    # 2. POST a span with that key (no tenant header — OTLP is bearer-authed).
    r = client.post(
        "/v1/traces",
        json=_otlp_payload("0af7651916cd43dd8448eb211c80319c"),
        headers={"Authorization": f"Bearer {raw_key}"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["accepted"] == 1

    # 3. Listing the spans via the tenant-authed route shows it.
    r = client.get(f"/repositories/{a_repo}/spans", headers=_auth(a_tenant))
    assert r.status_code == 200
    spans = r.json()
    assert len(spans) == 1
    assert spans[0]["trace_id"] == "0af7651916cd43dd8448eb211c80319c"
    assert spans[0]["service_name"] == "test-svc"

    # 4. Listing the keys shows the prefix but no raw key.
    r = client.get(f"/repositories/{a_repo}/ingest-keys", headers=_auth(a_tenant))
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 1
    assert "raw_key" not in rows[0]
    assert rows[0]["key_prefix"].startswith("rzlo_")


def test_otlp_rejects_unknown_key(tenant_a_b) -> None:
    client = TestClient(app)
    r = client.post(
        "/v1/traces",
        json=_otlp_payload("0af7651916cd43dd8448eb211c80319c"),
        headers={"Authorization": "Bearer rzlo_definitelynotreal"},
    )
    assert r.status_code == 401


def test_otlp_rejects_missing_authorization(tenant_a_b) -> None:
    client = TestClient(app)
    r = client.post(
        "/v1/traces",
        json=_otlp_payload("0af7651916cd43dd8448eb211c80319c"),
    )
    assert r.status_code == 401


def test_ingest_key_stays_in_its_tenant(tenant_a_b) -> None:
    """A key minted for tenant A's repo must not reach tenant B's data."""
    a_tenant, a_repo, b_tenant, b_repo = tenant_a_b
    client = TestClient(app)

    r = client.post(
        f"/repositories/{a_repo}/ingest-keys",
        json={"label": "a-key"},
        headers=_auth(a_tenant),
    )
    a_key = r.json()["raw_key"]

    # Send a span with A's key.
    r = client.post(
        "/v1/traces",
        json=_otlp_payload("00000000000000000000000000000001"),
        headers={"Authorization": f"Bearer {a_key}"},
    )
    assert r.status_code == 200

    # Tenant B must not see it on their repo.
    r = client.get(f"/repositories/{b_repo}/spans", headers=_auth(b_tenant))
    assert r.status_code == 200
    assert r.json() == []

    # Tenant B must get a 404 (not 403) listing A's spans by UUID.
    r = client.get(f"/repositories/{a_repo}/spans", headers=_auth(b_tenant))
    assert r.status_code == 404


def test_body_size_cap_rejects_before_buffering_entire_payload(tenant_a_b) -> None:
    """Content-Length larger than the cap is refused before body is read."""
    a_tenant, a_repo, _, _ = tenant_a_b
    client = TestClient(app)
    r = client.post(
        f"/repositories/{a_repo}/ingest-keys",
        json={"label": "size-test"},
        headers=_auth(a_tenant),
    )
    raw_key = r.json()["raw_key"]

    big_but_fake_cl = str(5 * 1024 * 1024)  # 5 MB; cap is 4 MB
    r = client.post(
        "/v1/traces",
        content=b"{}",
        headers={
            "Authorization": f"Bearer {raw_key}",
            "Content-Type": "application/json",
            "Content-Length": big_but_fake_cl,
        },
    )
    assert r.status_code == 413


def test_parse_rejects_negative_or_reversed_timestamps() -> None:
    payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": []},
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": "0af7651916cd43dd8448eb211c80319c",
                                "spanId": "b7ad6b7169203331",
                                "name": "x",
                                "startTimeUnixNano": "100",
                                "endTimeUnixNano": "50",
                            }
                        ]
                    }
                ],
            }
        ]
    }
    with pytest.raises(OtlpParseError, match=">="):
        parse_otlp_traces(payload)


def test_batch_cap_rejects_oversized_payload(tenant_a_b) -> None:
    a_tenant, a_repo, _, _ = tenant_a_b
    client = TestClient(app)
    r = client.post(
        f"/repositories/{a_repo}/ingest-keys",
        json={"label": "cap-test"},
        headers=_auth(a_tenant),
    )
    raw_key = r.json()["raw_key"]

    # 2001 spans > SpanIngestService.MAX_SPANS_PER_BATCH.
    many_spans = [
        {
            "traceId": "0af7651916cd43dd8448eb211c80319c",
            "spanId": f"{i:016x}",
            "name": f"op-{i}",
            "startTimeUnixNano": "1",
            "endTimeUnixNano": "2",
        }
        for i in range(2001)
    ]
    payload = {
        "resourceSpans": [
            {
                "resource": {"attributes": []},
                "scopeSpans": [{"spans": many_spans}],
            }
        ]
    }
    r = client.post(
        "/v1/traces",
        content=json.dumps(payload),
        headers={
            "Authorization": f"Bearer {raw_key}",
            "Content-Type": "application/json",
        },
    )
    # The parser short-circuits (400) before the service-layer cap (413)
    # on large payloads — either is a correct refusal.
    assert r.status_code in (400, 413)
    assert "2000" in r.text or "batch" in r.text.lower()
