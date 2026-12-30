"""Protocol + shared types for every AI provider implementation.

The point of this file: every other module in RIZALO depends on
``AIAdapter`` and never on a vendor SDK. This keeps the provider
swappable per ADR, and makes tests deterministic by giving us a
single seam to fake.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class Message:
    """A single turn in a chat-style conversation."""

    role: Role
    content: str


@dataclass(frozen=True)
class CostRecord:
    """Recorded on every successful completion.

    Phase 4+ persists these per tenant for the cost budget / rate limits.
    Costs are given as the provider reports them; the adapter does not
    guess from token counts.
    """

    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    # USD cost the provider reports, or None if it does not surface one.
    usd_cost: float | None = None


@dataclass(frozen=True)
class AIResponse:
    text: str
    stop_reason: str
    cost: CostRecord
    # Request id the provider echoed back, if any — handy for support.
    request_id: str | None = None
    # When the provider returns tool/function calls or structured output,
    # we hand those back parsed; structured is populated by complete_structured.
    structured: dict | None = field(default=None)


class AIAdapterError(RuntimeError):
    """Base class for adapter-level errors — never a raw vendor exception."""


class StructuredOutputError(AIAdapterError):
    """Raised when the model's reply cannot be parsed into the asked schema
    after retries."""


T = TypeVar("T", bound=BaseModel)


class AIAdapter(Protocol):
    """Every provider implementation must satisfy this surface.

    Keeping it narrow is deliberate — streaming, tool-use, caching and
    the rest arrive when we have a concrete use case for them, not
    speculatively.
    """

    provider: str
    default_model: str

    async def complete(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.0,
        system: str | None = None,
    ) -> AIResponse: ...

    async def complete_structured(
        self,
        messages: list[Message],
        schema: type[T],
        *,
        model: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.0,
        system: str | None = None,
        max_repair_attempts: int = 1,
    ) -> tuple[T, AIResponse]:
        """Ask for a reply that matches ``schema``. On a parse failure the
        adapter retries once with the parser error attached; a second failure
        raises ``StructuredOutputError``."""
        ...
