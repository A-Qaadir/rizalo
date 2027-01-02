"""Tenant AI credential management — the BYOK service layer.

Contract enforced here:

  - The plaintext key is accepted ONLY in set()/rotate(). It is
    Fernet-encrypted (app/ai/vault.py) before it reaches the DB.
  - No function on this service returns the plaintext to its caller
    EXCEPT `decrypt_for_use()`, which is only intended to be called
    from the adapter factory at request time.
  - `summary()` and `list_for_tenant()` return the fingerprint only —
    safe for the UI and for log lines.
  - Delete/rotate are immediate. There is no "grace period" for a
    revoked key; the next AI call from that tenant goes 503.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.vault import VaultDecryptError, VaultNotConfigured, fingerprint, get_vault
from app.models.ai_byok import TenantAICredential


@dataclass(frozen=True)
class CredentialSummary:
    """Display-safe summary. Contains no secret material."""
    id: UUID
    provider: str
    label: str
    key_fingerprint: str
    created_at: datetime
    last_used_at: datetime | None


class BYOKNotAvailable(RuntimeError):
    """Platform KEK is unset, so the platform cannot safely store
    tenant credentials. Surfaced as 503 at the router."""


class BYOKInvalidKey(ValueError):
    """The supplied plaintext is obviously not a valid Anthropic key
    (wrong prefix, too short). Cheap client-side-style guard so the
    user gets a helpful error before we encrypt and store garbage."""


def _require_vault():
    v = get_vault()
    if v is None:
        raise BYOKNotAvailable(
            "AI_CREDENTIALS_ENCRYPTION_KEY is not configured on this "
            "deployment, so the platform cannot safely store tenant "
            "AI credentials. Contact your operator."
        )
    return v


def _validate_anthropic_key(plaintext: str) -> None:
    s = (plaintext or "").strip()
    if not s.startswith("sk-ant-"):
        raise BYOKInvalidKey(
            "Anthropic API keys start with 'sk-ant-'. Check that you copied "
            "the full key from https://console.anthropic.com/settings/keys."
        )
    if len(s) < 40:
        raise BYOKInvalidKey(
            "That key looks too short to be a real Anthropic API key. "
            "Double-check you copied the whole value."
        )


def _to_summary(row: TenantAICredential) -> CredentialSummary:
    return CredentialSummary(
        id=row.id,
        provider=row.provider,
        label=row.label,
        key_fingerprint=row.key_fingerprint,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
    )


def set_or_rotate(
    session: Session,
    *,
    tenant_id: UUID,
    provider: str,
    plaintext_key: str,
    label: str = "",
) -> CredentialSummary:
    """Create the tenant's credential for this provider, or REPLACE
    it if one exists. Rotation is a one-shot — there is no 'primary
    plus backup' pair."""
    if provider != "anthropic":
        raise BYOKInvalidKey(
            f"provider={provider!r} is not supported. Only 'anthropic' today."
        )
    _validate_anthropic_key(plaintext_key)
    vault = _require_vault()

    ciphertext = vault.encrypt(plaintext_key)
    fp = fingerprint(plaintext_key)

    existing = session.execute(
        select(TenantAICredential)
        .where(TenantAICredential.tenant_id == tenant_id)
        .where(TenantAICredential.provider == provider)
    ).scalar_one_or_none()

    if existing is not None:
        existing.key_ciphertext = ciphertext
        existing.key_fingerprint = fp
        existing.label = label[:128]
        # `created_at` intentionally preserved so the row keeps its
        # identity. `last_used_at` reset — a freshly-rotated key has
        # never been used yet.
        existing.last_used_at = None
        session.commit()
        session.refresh(existing)
        return _to_summary(existing)

    row = TenantAICredential(
        tenant_id=tenant_id,
        provider=provider,
        key_ciphertext=ciphertext,
        key_fingerprint=fp,
        label=label[:128],
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _to_summary(row)


def list_for_tenant(
    session: Session, *, tenant_id: UUID,
) -> list[CredentialSummary]:
    rows = session.execute(
        select(TenantAICredential)
        .where(TenantAICredential.tenant_id == tenant_id)
        .order_by(TenantAICredential.created_at.desc())
    ).scalars()
    return [_to_summary(r) for r in rows]


def delete(session: Session, *, tenant_id: UUID, credential_id: UUID) -> bool:
    row = session.get(TenantAICredential, credential_id)
    if row is None or row.tenant_id != tenant_id:
        # 404-compatible — the caller maps False → 404 so no 403 is
        # ever surfaced (cross-tenant leak protection).
        return False
    session.delete(row)
    session.commit()
    return True


def decrypt_for_use(
    session: Session, *, tenant_id: UUID, provider: str,
) -> str | None:
    """Return the plaintext key for use by the adapter factory, or
    None if no credential is set for this tenant/provider. Updates
    last_used_at.

    THIS IS THE ONLY FUNCTION THAT RETURNS PLAINTEXT. Callers MUST
    treat the return value as secret: never log it, never return it
    from an API response, never include it in an error message. The
    one legitimate consumer is app/ai/__init__.py::get_ai_adapter_for_tenant().
    """
    vault = _require_vault()
    row = session.execute(
        select(TenantAICredential)
        .where(TenantAICredential.tenant_id == tenant_id)
        .where(TenantAICredential.provider == provider)
    ).scalar_one_or_none()
    if row is None:
        return None
    try:
        plaintext = vault.decrypt(row.key_ciphertext)
    except VaultDecryptError:
        # KEK was rotated without re-encrypting this row. Don't leak
        # the fingerprint (we have no reason to believe it's still the
        # same tenant who stored it). Treat as "no credential" and
        # let the router 503 — the operator needs to re-encrypt or
        # the tenant needs to re-enter.
        return None
    row.last_used_at = datetime.now(UTC)
    session.commit()
    return plaintext


__all__ = [
    "BYOKInvalidKey",
    "BYOKNotAvailable",
    "CredentialSummary",
    "decrypt_for_use",
    "delete",
    "list_for_tenant",
    "set_or_rotate",
    "VaultDecryptError",
    "VaultNotConfigured",
]
