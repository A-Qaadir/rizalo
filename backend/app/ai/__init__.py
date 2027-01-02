"""Provider-neutral AI adapter.

Nothing in the rest of the codebase imports an SDK directly. Every
call goes through ``AIAdapter``; the Anthropic implementation is the
default but can be swapped in tests or by configuration.
"""

from app.ai.adapter import (
    AIAdapter,
    AIAdapterError,
    AIResponse,
    CostRecord,
    Message,
    StructuredOutputError,
)
from app.ai.anthropic_adapter import AnthropicAdapter


def get_ai_adapter() -> AIAdapter | None:
    """Return a configured AI adapter, or None when none is available.

    Returning None (rather than raising) is deliberate: many code paths
    have a deterministic fallback (heuristic investigator, heuristic
    test generator, …) and can degrade gracefully. Callers that REQUIRE
    AI should check for None and surface the unavailability to the
    user rather than pretending it worked.

    Today: reads ANTHROPIC_API_KEY from settings; None if absent. Also
    returns None when settings.anthropic_api_key is an empty string,
    so a `.env` with `ANTHROPIC_API_KEY=` doesn't masquerade as
    configured.

    Swapping providers is a config change + an `elif` here.
    """
    from app.config import get_settings

    settings = get_settings()
    key = (settings.anthropic_api_key or "").strip()
    if not key:
        return None
    return AnthropicAdapter(api_key=key, default_model=settings.anthropic_default_model)


__all__ = [
    "AIAdapter",
    "AIAdapterError",
    "AIResponse",
    "AnthropicAdapter",
    "CostRecord",
    "Message",
    "StructuredOutputError",
    "get_ai_adapter",
]
