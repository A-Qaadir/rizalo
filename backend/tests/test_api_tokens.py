"""Phase 7d \u2014 bearer-token auth."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.tokens import InvalidToken, RevokedToken, TokenService
from app.db import SessionLocal, engine
from app.main import app
from app.models.api_token import ApiToken
from app.models.identity import Tenant


@pytest.fixture()
def tenant_a_b():
    a = uuid4()
    b = uuid4()
    with SessionLocal() as s:
        s.add_all([
            Tenant(id=a, slug=f"t-{a.hex[:6]}", display_name="A"),
            Tenant(id=b, slug=f"t-{b.hex[:6]}", display_name="B"),
        ])
        s.commit()
    try:
        yield a, b
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id IN (:a, :b)"), {"a": a, "b": b})


# ---- unit: TokenService ----


def test_mint_returns_raw_and_stores_only_hash(tenant_a_b) -> None:
    a, _ = tenant_a_b
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=a, name="ci")
    assert minted.raw_token.startswith("rzlo_")
    with SessionLocal() as s:
        row = s.get(ApiToken, minted.id)
        assert row.token_hash != minted.raw_token
        assert len(row.token_hash) == 64  # sha256 hex
        assert row.revoked_at is None


def test_verify_rejects_unknown_and_malformed(tenant_a_b) -> None:
    a, _ = tenant_a_b
    with SessionLocal() as s:
        svc = TokenService(s)
        with pytest.raises(InvalidToken):
            svc.verify("not-a-token")
        with pytest.raises(InvalidToken):
            svc.verify("rzlo_unknown-token-value")


def test_verify_rejects_revoked(tenant_a_b) -> None:
    a, _ = tenant_a_b
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=a, name="ci")
        TokenService(s).revoke(tenant_id=a, token_id=minted.id)
    with SessionLocal() as s:
        with pytest.raises(RevokedToken):
            TokenService(s).verify(minted.raw_token)


def test_verify_bumps_last_used_at(tenant_a_b) -> None:
    a, _ = tenant_a_b
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=a, name="ci")
    with SessionLocal() as s:
        row = s.get(ApiToken, minted.id)
        assert row.last_used_at is None
    with SessionLocal() as s:
        TokenService(s).verify(minted.raw_token)
    with SessionLocal() as s:
        row = s.get(ApiToken, minted.id)
        assert row.last_used_at is not None


def test_mint_name_uniqueness_per_tenant(tenant_a_b) -> None:
    a, _ = tenant_a_b
    with SessionLocal() as s:
        TokenService(s).mint(tenant_id=a, name="ci")
    with SessionLocal() as s:
        from sqlalchemy.exc import IntegrityError
        with pytest.raises(IntegrityError):
            TokenService(s).mint(tenant_id=a, name="ci")


# ---- integration: routes + bearer header path ----


def _auth(tenant_id: UUID) -> dict:
    return {"X-Dev-Tenant": str(tenant_id)}


def test_mint_route_returns_raw_token_exactly_once(tenant_a_b) -> None:
    a, _ = tenant_a_b
    client = TestClient(app)
    r = client.post(f"/tenants/{a}/tokens", json={"name": "ci"}, headers=_auth(a))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["raw_token"].startswith("rzlo_")

    # The listing endpoint does NOT include the raw token.
    r2 = client.get(f"/tenants/{a}/tokens", headers=_auth(a))
    assert r2.status_code == 200
    tokens = r2.json()["tokens"]
    assert len(tokens) == 1
    assert "raw_token" not in tokens[0]


def test_bearer_header_authenticates_as_token_tenant(tenant_a_b) -> None:
    a, _ = tenant_a_b
    client = TestClient(app)
    mint = client.post(f"/tenants/{a}/tokens", json={"name": "ci"}, headers=_auth(a)).json()
    raw = mint["raw_token"]

    # A request with ONLY a bearer header reaches a tenant-scoped
    # listing successfully.
    r = client.get(
        f"/tenants/{a}/tokens",
        headers={"Authorization": f"Bearer {raw}"},
    )
    assert r.status_code == 200, r.text


def test_bearer_cross_tenant_is_404(tenant_a_b) -> None:
    a, b = tenant_a_b
    client = TestClient(app)
    mint = client.post(f"/tenants/{a}/tokens", json={"name": "ci"}, headers=_auth(a)).json()
    raw = mint["raw_token"]
    # Tenant A's token hitting Tenant B's token listing -> 404.
    r = client.get(
        f"/tenants/{b}/tokens",
        headers={"Authorization": f"Bearer {raw}"},
    )
    assert r.status_code == 404


def test_bearer_revoked_is_401(tenant_a_b) -> None:
    a, _ = tenant_a_b
    client = TestClient(app)
    mint = client.post(f"/tenants/{a}/tokens", json={"name": "ci"}, headers=_auth(a)).json()
    raw = mint["raw_token"]
    r = client.delete(f"/tenants/{a}/tokens/{mint['id']}", headers=_auth(a))
    assert r.status_code == 204

    r2 = client.get(
        f"/tenants/{a}/tokens",
        headers={"Authorization": f"Bearer {raw}"},
    )
    assert r2.status_code == 401
    # Error envelope: {"error": {"code": ..., "message": ...}}
    assert "revoked" in r2.json()["error"]["message"].lower()


def test_malformed_bearer_is_401(tenant_a_b) -> None:
    client = TestClient(app)
    r = client.get(
        "/tenants/00000000-0000-0000-0000-000000000001/tokens",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert r.status_code == 401


def test_dev_header_rejected_in_non_local_env(tenant_a_b, monkeypatch) -> None:
    """In any non-local environment the dev header MUST NOT authenticate.
    A bearer token is still accepted; the dev header is a pure local
    convenience."""
    a, _ = tenant_a_b
    from app import tenancy as tenancy_mod

    original = tenancy_mod.get_settings()

    class _Prod:
        environment = "staging"
        autonomy_ceiling = original.autonomy_ceiling

    # Patch the name bound in tenancy's namespace — that's the one
    # get_principal resolves at call time.
    monkeypatch.setattr(tenancy_mod, "get_settings", lambda: _Prod())
    client = TestClient(app)
    r = client.get(f"/tenants/{a}/tokens", headers={"X-Dev-Tenant": str(a)})
    assert r.status_code == 401