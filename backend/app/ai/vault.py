"""Fernet-based at-rest encryption for tenant-supplied AI credentials.

Contract:

  - The plaintext key NEVER lives in a row. `encrypt()` returns the
    Fernet ciphertext (URL-safe base64); the ORM column stores that.
  - The KEK (platform-wide Fernet key) is read ONCE per process from
    `settings.ai_credentials_encryption_key`. It is never logged,
    never returned from any function, and never serialised.
  - When the KEK is unset, `get_vault()` returns None — callers treat
    that as "BYOK is not available on this deployment" and surface a
    503. We refuse to store secrets in plaintext just because an
    operator forgot to configure encryption.
  - `fingerprint()` returns a short, deterministic tag derived from
    the plaintext that is safe to display in the UI ("sk-ant-…xyz9").
    The fingerprint is NOT sensitive: by construction it reveals
    only the same first-4 + last-4 chars a user pasting their own
    key would already have seen.

No platform operator can decrypt a tenant's key outside of this
module's `decrypt()` call path. That call path is only reachable
from `app/ai/__init__.get_ai_adapter_for_tenant()`, which is only
reachable from request handlers that have already verified the
caller is operating on their own tenant.
"""

from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken


class VaultError(RuntimeError):
    """Base — never surfaces the plaintext or the KEK."""


class VaultNotConfigured(VaultError):
    """KEK is unset; BYOK is disabled on this deployment."""


class VaultDecryptError(VaultError):
    """Ciphertext does not decrypt under the current KEK. Caller
    treats this as 'key unusable — ask the user to re-enter it', NOT
    as 'the user's key is invalid'. The distinction matters because
    this error is typically an operator rotating the KEK without
    re-encrypting the existing rows."""


class Vault:
    """Thin wrapper over Fernet. Lives behind get_vault() so a process
    with no KEK configured cannot accidentally construct one."""

    def __init__(self, kek: bytes) -> None:
        # Validate once at construction — surfacing a bad KEK at boot
        # is better than at first encrypt().
        self._f = Fernet(kek)

    def encrypt(self, plaintext: str) -> str:
        return self._f.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._f.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise VaultDecryptError("ciphertext unreadable under current KEK") from exc


def fingerprint(plaintext: str) -> str:
    """Display-safe identifier for a stored key.

    Shape: `<first-4>…<last-4>` (e.g. `sk-a…xyz9`). Reveals nothing
    the user who pasted the key wouldn't already have seen. NEVER
    use this as an identifier for auth — it's a UX affordance, not a
    secret.
    """
    s = (plaintext or "").strip()
    if len(s) <= 8:
        # A key this short is effectively useless anyway; don't
        # reveal more of it than necessary.
        return "…" + "…" * max(0, len(s) - 1)
    return f"{s[:4]}…{s[-4:]}"


@lru_cache(maxsize=1)
def get_vault() -> Vault | None:
    """Return the process-wide Vault, or None if no KEK is configured.

    Cached because Fernet() validates the key on construction and
    there's no reason to re-do that per call. A config change needs
    a restart — which matches the operational reality of rotating a
    platform KEK.
    """
    from app.config import get_settings

    kek = (get_settings().ai_credentials_encryption_key or "").strip()
    if not kek:
        return None
    try:
        return Vault(kek.encode("ascii"))
    except Exception as exc:  # noqa: BLE001 — Fernet raises ValueError on bad input
        # Misconfiguration. Surface loudly rather than silently
        # disabling BYOK (a silent disable looks identical to "I
        # forgot to set the env var", which is a different fix).
        raise VaultNotConfigured(
            f"AI_CREDENTIALS_ENCRYPTION_KEY is set but not a valid Fernet key "
            f"(generate one with: python -c 'from cryptography.fernet import "
            f"Fernet; print(Fernet.generate_key().decode())'). "
            f"Underlying error type: {type(exc).__name__}"
        ) from None
