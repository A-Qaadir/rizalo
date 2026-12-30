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

__all__ = [
    "AIAdapter",
    "AIAdapterError",
    "AIResponse",
    "AnthropicAdapter",
    "CostRecord",
    "Message",
    "StructuredOutputError",
]
