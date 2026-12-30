"""API token mint + verify.

- Mint: generate a cryptographically random token, store only its
  sha256 hex; return the raw string ONCE in a MintedToken. CLAUDE.md
  \u00a75: "No hardcoded credentials. No secrets in logs or reports."
- Verify: constant-time compare of sha256(received) against stored
  hash; refuse revoked tokens; bump last_used_at on success.

Format is `rzlo_<base32-24chars>` (~120 bits of entropy). The prefix
is a GitHub-style token tag so secret scanners can find a leaked
token in logs or CI output quickly.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.api_token import ApiToken

_TOKEN_PREFIX = "rzlo_"


@dataclass(frozen=True)
class MintedToken:
    """Returned by mint() exactly once. The caller is responsible for
    handing the raw_token to the user; the server has no way to
    re-derive it from the stored hash."""
    id: UUID
    tenant_id: UUID
    name: str
    raw_token: str
    expires_at: datetime | None


class TokenError(Exception):
    """Base for token verification errors."""


class InvalidToken(TokenError):
    pass


class RevokedToken(TokenError):
    pass


class ExpiredToken(TokenError):
    """The token's expires_at is in the past. Distinct from invalid
    so the caller can surface a helpful 'please rotate' message
    instead of a generic 'bad credentials'."""


# Longest TTL we'll mint. 365 days matches the industry convention
# for rotating long-lived service credentials once a year. Shorter
# is fine; anything longer must be re-minted explicitly.
MAX_TTL_DAYS = 365


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _generate_raw() -> str:
    # 15 random bytes → 24 base32 chars after stripping padding.
    body = secrets.token_hex(16)
    return f"{_TOKEN_PREFIX}{body}"


class TokenService:
    def __init__(self, session: Session) -> None:
        self._session = session

    def mint(
        self, *, tenant_id: UUID, name: str, ttl_days: int | None = None,
    ) -> MintedToken:
        if not name or len(name) > 128:
            raise ValueError("token name must be 1-128 chars")
        expires_at: datetime | None = None
        if ttl_days is not None:
            if ttl_days < 1 or ttl_days > MAX_TTL_DAYS:
                raise ValueError(f"ttl_days must be 1..{MAX_TTL_DAYS}")
            expires_at = datetime.now(timezone.utc) + timedelta(days=ttl_days)
        raw = _generate_raw()
        row = ApiToken(
            tenant_id=tenant_id,
            name=name,
            token_hash=_hash(raw),
            expires_at=expires_at,
        )
        self._session.add(row)
        self._session.commit()
        self._session.refresh(row)
        return MintedToken(
            id=row.id, tenant_id=tenant_id, name=name,
            raw_token=raw, expires_at=row.expires_at,
        )

    def verify(self, raw: str) -> ApiToken:
        """Return the owning row on success. Raises on invalid/revoked
        /expired. Uses hmac.compare_digest to resist timing analysis
        on the hash comparison; the DB lookup itself is indexed so the
        timing signal there is dominated by the hash comparison anyway.

        Ordering of the checks matters:
          revoked  → RevokedToken  (a revoked token stays revoked
                                    even after it expires)
          expired  → ExpiredToken  (surfaced distinctly so a client
                                    can offer "rotate" instead of
                                    "contact admin")
        """
        if not raw or not raw.startswith(_TOKEN_PREFIX):
            raise InvalidToken("malformed token")
        candidate_hash = _hash(raw)
        row = self._session.execute(
            select(ApiToken).where(ApiToken.token_hash == candidate_hash)
        ).scalar_one_or_none()
        if row is None:
            raise InvalidToken("unknown token")
        # Belt-and-suspenders constant-time compare against the stored
        # hash — the DB lookup already uses equality but this guards
        # against a future change that might fetch by prefix.
        if not hmac.compare_digest(row.token_hash, candidate_hash):
            raise InvalidToken("hash mismatch")
        if row.revoked_at is not None:
            raise RevokedToken("token revoked")
        if row.expires_at is not None and row.expires_at <= datetime.now(timezone.utc):
            raise ExpiredToken("token expired")
        row.last_used_at = datetime.now(timezone.utc)
        self._session.commit()
        return row

    def revoke(self, *, tenant_id: UUID, token_id: UUID) -> bool:
        row = self._session.get(ApiToken, token_id)
        if row is None or row.tenant_id != tenant_id or row.revoked_at is not None:
            return False
        row.revoked_at = datetime.now(timezone.utc)
        self._session.commit()
        return True

    def list_for_tenant(self, tenant_id: UUID) -> list[ApiToken]:
        return list(self._session.execute(
            select(ApiToken)
            .where(ApiToken.tenant_id == tenant_id)
            .order_by(ApiToken.created_at.desc())
        ).scalars())
