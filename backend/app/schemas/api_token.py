"""API token schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ApiTokenCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)


class ApiTokenMintedOut(BaseModel):
    """Returned once at creation. raw_token is never re-derivable."""
    id: UUID
    name: str
    created_at: datetime
    raw_token: str = Field(..., description="Shown ONCE; store it securely.")


class ApiTokenOut(BaseModel):
    id: UUID
    name: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class ApiTokenListOut(BaseModel):
    tokens: list[ApiTokenOut]
