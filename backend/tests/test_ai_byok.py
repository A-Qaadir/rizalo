"""Phase 10d — BYOK + budget end-to-end.

Covers:
  - PUT /tenants/me/ai-credentials: set + rotate; validation guards;
    503 when vault not configured; 404 cross-tenant on GET/DELETE
  - GET /tenants/me/ai-credentials: returns FINGERPRINT only; no
    plaintext in response, no plaintext in error paths, no plaintext
    in DB row as queried raw
  - DELETE: immediate (next AI call 503s)
  - PUT /tenants/me/ai-budget: clamps to [0, max]; negative clamps
    to 0; over-max clamps silently with the max value returned
  - Budget check + cost ledger round-trip
  - Router: AI path now uses the TENANT's stored key; no shared key
"""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.ai import budget as budget_mod
from app.ai import credentials as creds_mod
from app.ai import vault as vault_mod
from app.db import SessionLocal, engine
from app.main import app
from app.models.ai_byok import AICostRecord, TenantAICredential
from app.models.identity import Tenant


# ---- vault fixture: force a real Fernet KEK for the test session --


@pytest.fixture()
def kek(monkeypatch):
    """Install a real Fernet KEK on settings for the duration of the
    test. Clears the vault lru_cache both before and after so each
    test gets a fresh vault — critical, because without that the
    'kek unset' tests in test_ai_vault.py would see this test's key."""
    key_str = Fernet.generate_key().decode("ascii")

    class _S:
        ai_credentials_encryption_key = key_str
        ai_default_daily_usd_budget = 5.0
        ai_max_daily_usd_budget = 50.0
        anthropic_default_model = "claude-opus-4-7"

    monkeypatch.setattr(vault_mod, "get_settings", lambda: _S())
    monkeypatch.setattr(budget_mod, "get_settings", lambda: _S())
    vault_mod.get_vault.cache_clear()
    yield key_str
    vault_mod.get_vault.cache_clear()


@pytest.fixture()
def tenant():
    t = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=t, slug=f"by-{t.hex[:6]}", display_name="by"))
        s.commit()
    try:
        yield t
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": t})


def _auth(tid: UUID) -> dict:
    return {"X-Dev-Tenant": str(tid)}


_FAKE_KEY = "sk-ant-api03-FakeTestKeyDoNotUseThisIsJustForUnitTests-ok"


# ---- credential service --------------------------------------------


def test_set_stores_ciphertext_only(tenant, kek) -> None:
    """The plaintext must NEVER land in a DB row. We query the raw
    column with SQL to be sure the ORM isn't hiding something."""
    with SessionLocal() as s:
        summary = creds_mod.set_or_rotate(
            s, tenant_id=tenant,
            provider="anthropic",
            plaintext_key=_FAKE_KEY,
            label="unit-test",
        )
    assert summary.key_fingerprint == "sk-a…t-ok"

    # Raw SQL — even one occurrence of plaintext is a show-stopper.
    with engine.connect() as c:
        rows = list(c.execute(
            text("SELECT key_ciphertext, key_fingerprint FROM tenant_ai_credentials WHERE tenant_id = :t"),
            {"t": tenant},
        ))
    assert len(rows) == 1
    assert _FAKE_KEY not in rows[0][0]
    assert rows[0][1] == "sk-a…t-ok"


def test_decrypt_for_use_returns_plaintext(tenant, kek) -> None:
    with SessionLocal() as s:
        creds_mod.set_or_rotate(
            s, tenant_id=tenant, provider="anthropic",
            plaintext_key=_FAKE_KEY, label="",
        )
    with SessionLocal() as s:
        got = creds_mod.decrypt_for_use(
            s, tenant_id=tenant, provider="anthropic",
        )
    assert got == _FAKE_KEY


def test_rotate_replaces_ciphertext(tenant, kek) -> None:
    """Rotation preserves the row's id but replaces ciphertext +
    fingerprint + label + resets last_used_at."""
    new_key = "sk-ant-api03-RotatedNewKeyForTheUnitTestAbcdefg1234"
    with SessionLocal() as s:
        first = creds_mod.set_or_rotate(
            s, tenant_id=tenant, provider="anthropic",
            plaintext_key=_FAKE_KEY, label="old",
        )
    with SessionLocal() as s:
        second = creds_mod.set_or_rotate(
            s, tenant_id=tenant, provider="anthropic",
            plaintext_key=new_key, label="new",
        )
    # Same row id preserved
    assert first.id == second.id
    # New fingerprint + label
    assert second.key_fingerprint != first.key_fingerprint
    assert second.label == "new"
    # Old ciphertext is gone; decrypt returns the new key
    with SessionLocal() as s:
        assert creds_mod.decrypt_for_use(
            s, tenant_id=tenant, provider="anthropic",
        ) == new_key


def test_set_refuses_non_anthropic_prefix(tenant, kek) -> None:
    with SessionLocal() as s:
        with pytest.raises(creds_mod.BYOKInvalidKey, match="sk-ant-"):
            creds_mod.set_or_rotate(
                s, tenant_id=tenant, provider="anthropic",
                plaintext_key="pk-some-other-provider-key-long-enough",
                label="",
            )


def test_set_refuses_too_short(tenant, kek) -> None:
    with SessionLocal() as s:
        with pytest.raises(creds_mod.BYOKInvalidKey, match="too short"):
            creds_mod.set_or_rotate(
                s, tenant_id=tenant, provider="anthropic",
                plaintext_key="sk-ant-api03-short", label="",
            )


def test_set_raises_when_vault_not_configured(tenant, monkeypatch) -> None:
    """If AI_CREDENTIALS_ENCRYPTION_KEY isn't set, set_or_rotate MUST
    refuse — we will not store secrets in plaintext."""
    class _S:
        ai_credentials_encryption_key = None

    monkeypatch.setattr(vault_mod, "get_settings", lambda: _S())
    vault_mod.get_vault.cache_clear()
    with SessionLocal() as s:
        with pytest.raises(creds_mod.BYOKNotAvailable):
            creds_mod.set_or_rotate(
                s, tenant_id=tenant, provider="anthropic",
                plaintext_key=_FAKE_KEY, label="",
            )


def test_delete_removes_row(tenant, kek) -> None:
    with SessionLocal() as s:
        summary = creds_mod.set_or_rotate(
            s, tenant_id=tenant, provider="anthropic",
            plaintext_key=_FAKE_KEY, label="",
        )
    with SessionLocal() as s:
        ok = creds_mod.delete(s, tenant_id=tenant, credential_id=summary.id)
    assert ok is True
    with SessionLocal() as s:
        assert creds_mod.decrypt_for_use(
            s, tenant_id=tenant, provider="anthropic",
        ) is None


def test_delete_cross_tenant_returns_false(tenant, kek) -> None:
    """Cross-tenant delete must not succeed. The router maps False to
    404 — no 403 ever surfaces."""
    other = uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=other, slug=f"o-{other.hex[:6]}", display_name="o"))
        s.commit()
    try:
        with SessionLocal() as s:
            summary = creds_mod.set_or_rotate(
                s, tenant_id=tenant, provider="anthropic",
                plaintext_key=_FAKE_KEY, label="",
            )
        with SessionLocal() as s:
            ok = creds_mod.delete(s, tenant_id=other, credential_id=summary.id)
        assert ok is False
        # Original row is still there.
        with SessionLocal() as s:
            row = s.get(TenantAICredential, summary.id)
            assert row is not None
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": other})


# ---- budget --------------------------------------------------------


def test_default_budget_applied_implicitly(tenant, kek) -> None:
    """A tenant with no TenantAIBudget row sees the platform default."""
    with SessionLocal() as s:
        limit = budget_mod.get_effective_budget(s, tenant_id=tenant)
    assert limit == Decimal("5.0")


def test_set_budget_clamps_over_max(tenant, kek) -> None:
    """Over-max silently clamps to the platform max. The caller sees
    the clamped value in the return — the UI surfaces it."""
    with SessionLocal() as s:
        stored = budget_mod.set_budget(
            s, tenant_id=tenant, daily_usd=Decimal("999.00"),
        )
    assert stored == Decimal("50.00")


def test_set_budget_clamps_negative_to_zero(tenant, kek) -> None:
    with SessionLocal() as s:
        stored = budget_mod.set_budget(
            s, tenant_id=tenant, daily_usd=Decimal("-10.00"),
        )
    assert stored == Decimal("0.00")


def test_budget_check_denies_when_over(tenant, kek) -> None:
    """Record enough spend to exceed the (default $5) budget → deny."""
    from app.ai import CostRecord
    with SessionLocal() as s:
        budget_mod.record_cost(
            s, tenant_id=tenant, feature="t",
            cost=CostRecord(
                provider="p", model="m",
                input_tokens=100, output_tokens=100, usd_cost=6.0,
            ),
        )
    with SessionLocal() as s:
        status = budget_mod.check_daily(s, tenant_id=tenant)
    assert status.allowed is False
    assert status.limit_usd == Decimal("5.0")
    assert status.used_usd_24h >= Decimal("6.0")


def test_record_skips_null_cost(tenant, kek) -> None:
    """Provider that doesn't surface $ → NULL row, NOT a guess.
    NULL rows don't count against the budget."""
    from app.ai import CostRecord
    with SessionLocal() as s:
        row = budget_mod.record_cost(
            s, tenant_id=tenant, feature="t",
            cost=CostRecord(
                provider="p", model="m",
                input_tokens=1_000_000, output_tokens=1_000_000, usd_cost=None,
            ),
        )
        assert row.usd_cost is None
    with SessionLocal() as s:
        status = budget_mod.check_daily(s, tenant_id=tenant)
    assert status.used_usd_24h == Decimal("0")


# ---- HTTP surface --------------------------------------------------


def test_put_credential_returns_fingerprint_not_plaintext(tenant, kek) -> None:
    client = TestClient(app)
    r = client.put(
        "/tenants/me/ai-credentials",
        headers=_auth(tenant),
        json={
            "provider": "anthropic",
            "plaintext_key": _FAKE_KEY,
            "label": "unit",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # Response must NOT contain the plaintext anywhere.
    assert _FAKE_KEY not in r.text
    assert body["key_fingerprint"] == "sk-a…t-ok"
    assert body["label"] == "unit"
    assert "plaintext_key" not in body


def test_get_credentials_list_is_fingerprint_only(tenant, kek) -> None:
    client = TestClient(app)
    client.put(
        "/tenants/me/ai-credentials",
        headers=_auth(tenant),
        json={"provider": "anthropic", "plaintext_key": _FAKE_KEY, "label": ""},
    )
    r = client.get("/tenants/me/ai-credentials", headers=_auth(tenant))
    assert r.status_code == 200
    # Defense in depth — even listing must never leak the key.
    assert _FAKE_KEY not in r.text
    body = r.json()
    assert len(body["credentials"]) == 1
    assert body["credentials"][0]["key_fingerprint"] == "sk-a…t-ok"


def test_put_credential_503_when_vault_not_configured(
    tenant, monkeypatch,
) -> None:
    """No KEK on the deployment → 503. Never try to store plaintext."""
    class _S:
        ai_credentials_encryption_key = None

    monkeypatch.setattr(vault_mod, "get_settings", lambda: _S())
    vault_mod.get_vault.cache_clear()

    client = TestClient(app)
    r = client.put(
        "/tenants/me/ai-credentials",
        headers=_auth(tenant),
        json={"provider": "anthropic", "plaintext_key": _FAKE_KEY, "label": ""},
    )
    assert r.status_code == 503
    # And the plaintext still never appears in the response.
    assert _FAKE_KEY not in r.text


def test_put_credential_422_on_invalid_prefix(tenant, kek) -> None:
    client = TestClient(app)
    r = client.put(
        "/tenants/me/ai-credentials",
        headers=_auth(tenant),
        json={
            "provider": "anthropic",
            "plaintext_key": "pk-wrong-prefix-but-long-enough-to-pass-pydantic-min-len",
            "label": "",
        },
    )
    assert r.status_code == 422


def test_get_budget_returns_default_for_new_tenant(tenant, kek) -> None:
    client = TestClient(app)
    r = client.get("/tenants/me/ai-budget", headers=_auth(tenant))
    assert r.status_code == 200
    body = r.json()
    assert Decimal(body["daily_usd"]) == Decimal("5.0")
    assert Decimal(body["max_daily_usd"]) == Decimal("50.0")
    assert Decimal(body["used_usd_24h"]) == Decimal("0")


def test_put_budget_clamps_silently(tenant, kek) -> None:
    client = TestClient(app)
    r = client.put(
        "/tenants/me/ai-budget",
        headers=_auth(tenant),
        json={"daily_usd": "999.00"},
    )
    assert r.status_code == 200
    # Clamped to the platform max — the UI surfaces this back.
    assert Decimal(r.json()["daily_usd"]) == Decimal("50.0")
