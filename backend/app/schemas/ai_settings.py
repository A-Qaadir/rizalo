"""BYOK + budget HTTP schemas.

Never carry plaintext key material in any response. The input
`plaintext_key` is accepted on set/rotate and immediately encrypted;
it is never echoed back.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class AICredentialSetIn(BaseModel):
    """Set or rotate the tenant's AI provider credential."""

    provider: str = Field(default="anthropic", pattern=r"^anthropic$")
    plaintext_key: str = Field(
        ...,
        min_length=40,
        max_length=512,
        description=(
            "Paste your Anthropic API key (starts with 'sk-ant-'). "
            "It is encrypted immediately and never returned by any endpoint."
        ),
    )
    label: str = Field(default="", max_length=128)

    @field_validator("plaintext_key")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class AICredentialOut(BaseModel):
    """Display-safe view of a stored credential. Fingerprint only."""

    id: UUID
    provider: str
    label: str
    key_fingerprint: str
    created_at: datetime
    last_used_at: datetime | None


class AICredentialListOut(BaseModel):
    credentials: list[AICredentialOut]


class AIBudgetOut(BaseModel):
    """Per-tenant budget snapshot + current 24h usage."""

    daily_usd: Decimal
    used_usd_24h: Decimal
    max_daily_usd: Decimal
    # What the platform would pick if this tenant has no budget row
    # yet. Surfaced so the UI can say "your current default is $5".
    default_daily_usd: Decimal


class AIBudgetSetIn(BaseModel):
    """Set the tenant's daily $ ceiling. Values over the platform max
    are clamped silently (see app/ai/budget.py::_clamp_budget)."""

    daily_usd: Decimal = Field(..., ge=0, le=10_000)
