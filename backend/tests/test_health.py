"""Health + readiness probes against real Postgres + Redis.

The failure test shows the envelope shape for a bad request.
"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_healthz_is_always_ok(client: TestClient) -> None:
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "rizalo-api"}
    assert "X-Correlation-Id" in r.headers


def test_readyz_passes_against_real_services(client: TestClient) -> None:
    r = client.get("/readyz")
    assert r.status_code == 200, r.text
    payload = r.json()
    assert payload["status"] == "ready"
    assert payload["checks"]["postgres"] == "ok"
    assert payload["checks"]["redis"] == "ok"


def test_unknown_route_returns_envelope(client: TestClient) -> None:
    r = client.get("/this-route-does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert body["error"]["code"] == "http_404"
    assert "correlation_id" in body["error"]
    assert body["error"]["correlation_id"] == r.headers["X-Correlation-Id"]
