"""Phase 9a \u2014 token expiry.

Narrow focus: everything that changes when expires_at is set, and the
back-compat guarantee that unset expires_at keeps the pre-0010
behaviour. Does NOT re-test what test_api_tokens.py already covers
(mint shape, hash-only storage, revoke semantics).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth.tokens import (
    ExpiredToken,
    InvalidToken,
    MAX_TTL_DAYS,
    RevokedToken,
    TokenService,
)
from app.db import SessionLocal, engine
from app.main import app
from app.models.api_token import ApiToken
from app.models.identity import Tenant


@pytest.fixture()
def tenant():
    t = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=t, slug=f"t-{t.hex[:6]}", display_name="T"))
        s.commit()
    try:
        yield t
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": t})


# ---- mint: ttl_days plumbing ----


def test_mint_without_ttl_has_null_expiry(tenant) -> None:
    """Back-compat: a mint call with no ttl behaves exactly as before
    0010 \u2014 the token never expires."""
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=tenant, name="svc")
    assert minted.expires_at is None


def test_mint_with_ttl_sets_future_expiry(tenant) -> None:
    before = datetime.now(timezone.utc)
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=tenant, name="svc", ttl_days=30)
    after = datetime.now(timezone.utc)

    assert minted.expires_at is not None
    # expires_at should be ~30 days after now; allow a 5s window for
    # the test's own execution time.
    expected_min = before + timedelta(days=30)
    expected_max = after + timedelta(days=30)
    assert expected_min <= minted.expires_at <= expected_max


@pytest.mark.parametrize("bad", [0, -1, MAX_TTL_DAYS + 1, 10_000])
def test_mint_rejects_bad_ttl(tenant, bad) -> None:
    with SessionLocal() as s:
        with pytest.raises(ValueError, match="ttl_days must be"):
            TokenService(s).mint(tenant_id=tenant, name="svc", ttl_days=bad)


# ---- verify: expired tokens ----


def test_verify_rejects_expired_token(tenant) -> None:
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=tenant, name="svc", ttl_days=1)
        # Force it into the past.
        row = s.get(ApiToken, minted.id)
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        s.commit()

    with SessionLocal() as s:
        with pytest.raises(ExpiredToken):
            TokenService(s).verify(minted.raw_token)


def test_verify_accepts_token_before_expiry(tenant) -> None:
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=tenant, name="svc", ttl_days=30)

    with SessionLocal() as s:
        row = TokenService(s).verify(minted.raw_token)
        assert row.tenant_id == tenant


def test_verify_null_expiry_still_works(tenant) -> None:
    """The back-compat path: a token minted with no ttl must keep
    working no matter how old it gets."""
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=tenant, name="svc")
        row = s.get(ApiToken, minted.id)
        # Pretend created_at is years ago. expires_at stays NULL.
        row.created_at = datetime.now(timezone.utc) - timedelta(days=3650)
        s.commit()

    with SessionLocal() as s:
        row = TokenService(s).verify(minted.raw_token)
        assert row.expires_at is None


def test_revoke_beats_expiry(tenant) -> None:
    """A revoked token stays revoked even if it's also expired.
    RevokedToken is raised, not ExpiredToken."""
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=tenant, name="svc", ttl_days=1)
        row = s.get(ApiToken, minted.id)
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        row.revoked_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        s.commit()

    with SessionLocal() as s:
        with pytest.raises(RevokedToken):
            TokenService(s).verify(minted.raw_token)


# ---- HTTP surface: 401 with distinct message ----


def test_expired_bearer_returns_401_with_expired_message(tenant) -> None:
    """The caller must be able to tell 'expired' from 'invalid' so
    they can offer a rotate-flow instead of a generic auth error."""
    with SessionLocal() as s:
        minted = TokenService(s).mint(tenant_id=tenant, name="svc", ttl_days=1)
        row = s.get(ApiToken, minted.id)
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        s.commit()

    client = TestClient(app)
    r = client.get(
        f"/tenants/{tenant}/tokens",
        headers={"Authorization": f"Bearer {minted.raw_token}"},
    )
    assert r.status_code == 401
    # Error envelope: {"error": {"code": "http_401", "message": ...}}
    body = r.json()["error"]
    assert "expired" in body["message"].lower()


# ---- router: TTL plumbed through on mint ----


def test_router_mint_returns_expires_at(tenant) -> None:
    client = TestClient(app)
    r = client.post(
        f"/tenants/{tenant}/tokens",
        headers={"X-Dev-Tenant": str(tenant)},
        json={"name": "rotating-svc", "ttl_days": 7},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["expires_at"] is not None
    # ISO8601 \u2014 just confirm it parses and lies in the right window.
    expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    assert now + timedelta(days=6) < expires < now + timedelta(days=8)


def test_router_mint_rejects_ttl_zero(tenant) -> None:
    client = TestClient(app)
    r = client.post(
        f"/tenants/{tenant}/tokens",
        headers={"X-Dev-Tenant": str(tenant)},
        json={"name": "bad", "ttl_days": 0},
    )
    # Pydantic ge=1 catches this before the service layer.
    assert r.status_code == 422
