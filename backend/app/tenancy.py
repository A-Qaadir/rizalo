"""Tenant + principal binding — the one entry point for authz claims.

Phase 4 scaffolds the contract without real auth: a dev-only header
sets the tenant/principal so downstream code can be written against
the final shape. Phase 5 wires JWT/OIDC and removes the dev path.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request

from app.config import get_settings


@dataclass(frozen=True)
class Principal:
    tenant_id: UUID
    user_id: UUID
    autonomy_ceiling: str  # "L0".."L5"


DEV_TENANT = UUID("00000000-0000-0000-0000-000000000001")
DEV_USER = UUID("00000000-0000-0000-0000-000000000002")


def get_principal(
    request: Request,
    x_dev_tenant: str | None = Header(default=None),
    x_dev_user: str | None = Header(default=None),
) -> Principal:
    settings = get_settings()
    if settings.environment != "local":
        # Phase 5 replaces this with real auth; refuse hard until then.
        raise HTTPException(status_code=401, detail="Authentication not configured.")
    tenant = UUID(x_dev_tenant) if x_dev_tenant else DEV_TENANT
    user = UUID(x_dev_user) if x_dev_user else DEV_USER
    return Principal(tenant_id=tenant, user_id=user, autonomy_ceiling=settings.autonomy_ceiling)


RequirePrincipal = Depends(get_principal)
