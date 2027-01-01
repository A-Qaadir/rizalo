"""Tenant + principal binding — the one entry point for authz claims.

Phase 7d: bearer-token auth is the primary path. The dev header still
works in `local` env only, for test suites and local smoke scripts;
any other environment rejects it outright. CLAUDE.md §5 non-negotiable:
no hardcoded credentials, no secrets in logs.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth.tokens import ExpiredToken, InvalidToken, RevokedToken, TokenService
from app.config import get_settings
from app.db import get_session


@dataclass(frozen=True)
class Principal:
    tenant_id: UUID
    user_id: UUID
    autonomy_ceiling: str  # "L0".."L5"


DEV_TENANT = UUID("00000000-0000-0000-0000-000000000001")
DEV_USER = UUID("00000000-0000-0000-0000-000000000002")


def _parse_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def get_principal(
    request: Request,
    authorization: str | None = Header(default=None),
    x_dev_tenant: str | None = Header(default=None),
    x_dev_user: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> Principal:
    settings = get_settings()
    raw = _parse_bearer(authorization)
    if raw is not None:
        try:
            row = TokenService(session).verify(raw)
        except RevokedToken as exc:
            raise HTTPException(status_code=401, detail="token revoked") from exc
        except ExpiredToken as exc:
            # Distinct message (not "invalid") so a well-behaved client
            # can surface a "please rotate" prompt instead of a generic
            # auth failure. The distinction is safe to leak: an attacker
            # with a valid-but-expired token already knew it was valid.
            raise HTTPException(status_code=401, detail="token expired") from exc
        except InvalidToken as exc:
            raise HTTPException(status_code=401, detail="invalid token") from exc
        return Principal(
            tenant_id=row.tenant_id,
            user_id=DEV_USER,  # per-user principals arrive in a later ADR
            autonomy_ceiling=settings.autonomy_ceiling,
        )

    # Dev header fallback — ONLY in local env. Any other environment
    # that receives neither bearer nor valid dev-local setup is 401.
    if settings.environment != "local":
        raise HTTPException(status_code=401, detail="authentication required")

    tenant = UUID(x_dev_tenant) if x_dev_tenant else DEV_TENANT
    user = UUID(x_dev_user) if x_dev_user else DEV_USER
    return Principal(tenant_id=tenant, user_id=user, autonomy_ceiling=settings.autonomy_ceiling)


RequirePrincipal = Depends(get_principal)
