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


def get_ai_adapter_for_tenant(session, *, tenant_id) -> AIAdapter | None:
    """Return an AIAdapter using THE TENANT'S own stored credential.

    Phase 10d (BYOK) contract:
      - The process-level `ANTHROPIC_API_KEY` is NOT consulted. The
        platform never talks to an AI provider using an operator's key
        on behalf of a tenant — it would conflate billing and leak
        usage across tenants.
      - If the tenant has not set their own key, returns None. The
        router then surfaces a clear 503 telling them to configure one.
      - If BYOK is not available on this deployment (no platform KEK
        configured), decrypt_for_use raises BYOKNotAvailable; we let
        that propagate so the router returns 503 with the "contact
        your operator" message.
    """
    from app.ai.credentials import decrypt_for_use
    from app.config import get_settings

    plaintext = decrypt_for_use(session, tenant_id=tenant_id, provider="anthropic")
    if plaintext is None:
        return None
    return AnthropicAdapter(
        api_key=plaintext,
        default_model=get_settings().anthropic_default_model,
    )


__all__ = [
    "AIAdapter",
    "AIAdapterError",
    "AIResponse",
    "AnthropicAdapter",
    "CostRecord",
    "Message",
    "StructuredOutputError",
    "get_ai_adapter_for_tenant",
]
