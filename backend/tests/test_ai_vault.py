"""Phase 10d — Fernet vault + fingerprint unit tests.

No DB, no network. The vault module is a thin Fernet wrapper; the
tests here guard its two real invariants: (1) ciphertext round-trips,
and (2) a bad / missing KEK does the right thing.
"""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from app.ai import vault as vault_mod
from app.ai.vault import Vault, VaultDecryptError, VaultNotConfigured, fingerprint


def test_fingerprint_reveals_only_first_4_and_last_4() -> None:
    key = "sk-ant-api03-ABCDEFGHIJKLMNOPqrstuvwxyz"
    fp = fingerprint(key)
    assert fp == "sk-a…wxyz"
    # No middle chars leak
    assert "ABCDEFGH" not in fp
    assert "qrstuvwx" not in fp


@pytest.mark.parametrize("short", ["", "x", "abc", "12345678"])
def test_fingerprint_hides_short_values(short) -> None:
    """A key this short is useless anyway; don't reveal its length or
    chars verbatim."""
    fp = fingerprint(short)
    # Must not be the raw value
    assert fp != short


def test_vault_roundtrip() -> None:
    kek = Fernet.generate_key()
    v = Vault(kek)
    plaintext = "sk-ant-api03-ThisIsATestKeyFortyThreeCharsLong1"
    ct = v.encrypt(plaintext)
    # Ciphertext is URL-safe base64 — no secret material visible
    assert plaintext not in ct
    assert v.decrypt(ct) == plaintext


def test_vault_rejects_wrong_kek() -> None:
    v1 = Vault(Fernet.generate_key())
    v2 = Vault(Fernet.generate_key())
    ct = v1.encrypt("sk-ant-api03-x" * 3)
    with pytest.raises(VaultDecryptError):
        v2.decrypt(ct)


def test_get_vault_returns_none_when_kek_unset(monkeypatch) -> None:
    class _S:
        ai_credentials_encryption_key = None

    monkeypatch.setattr(vault_mod, "get_settings", lambda: _S())
    # Clear the lru_cache so the stub takes effect.
    vault_mod.get_vault.cache_clear()
    assert vault_mod.get_vault() is None


def test_get_vault_returns_none_when_kek_empty_string(monkeypatch) -> None:
    class _S:
        ai_credentials_encryption_key = "   "

    monkeypatch.setattr(vault_mod, "get_settings", lambda: _S())
    vault_mod.get_vault.cache_clear()
    assert vault_mod.get_vault() is None


def test_get_vault_raises_when_kek_malformed(monkeypatch) -> None:
    """Misconfiguration must surface loudly, not silently disable BYOK
    (a silent disable looks identical to 'operator forgot to set it',
    which is a different fix)."""
    class _S:
        ai_credentials_encryption_key = "this-is-not-a-valid-fernet-key"

    monkeypatch.setattr(vault_mod, "get_settings", lambda: _S())
    vault_mod.get_vault.cache_clear()
    with pytest.raises(VaultNotConfigured):
        vault_mod.get_vault()
