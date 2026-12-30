"""Anthropic implementation of ``AIAdapter``.

Direct HTTPS calls via ``httpx`` instead of pulling in the vendor SDK —
one less transitive surface, and the Messages API is small enough that
the wire format is easier to pin than a monkey-patchable client.
"""

from __future__ import annotations

import json
import re
from typing import TypeVar

import httpx
import structlog
from pydantic import BaseModel, ValidationError

from app.ai.adapter import (
    AIAdapter,
    AIAdapterError,
    AIResponse,
    CostRecord,
    Message,
    StructuredOutputError,
)
from app.config import get_settings

logger = structlog.get_logger(__name__)

_API_URL = "https://api.anthropic.com/v1/messages"
_API_VERSION = "2023-06-01"
_DEFAULT_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=30.0, pool=10.0)

T = TypeVar("T", bound=BaseModel)


class AnthropicAdapter(AIAdapter):
    provider = "anthropic"

    def __init__(
        self,
        api_key: str | None = None,
        default_model: str | None = None,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.anthropic_api_key
        self.default_model = default_model or settings.anthropic_default_model
        self._http = http_client or httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT)

    async def complete(
        self,
        messages: list[Message],
        *,
        model: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.0,
        system: str | None = None,
    ) -> AIResponse:
        if not self._api_key:
            raise AIAdapterError(
                "ANTHROPIC_API_KEY not configured — call AnthropicAdapter(api_key=...) or set the env var."
            )

        payload: dict = {
            "model": model or self.default_model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        if system is not None:
            payload["system"] = system

        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": _API_VERSION,
            "content-type": "application/json",
        }

        try:
            resp = await self._http.post(_API_URL, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise AIAdapterError(f"transport error: {type(exc).__name__}") from exc

        if resp.status_code >= 400:
            detail = resp.text[:500]
            raise AIAdapterError(
                f"anthropic returned {resp.status_code}: {detail}"
            )

        body = resp.json()
        text = _extract_text(body)
        usage = body.get("usage", {})
        cost = CostRecord(
            provider=self.provider,
            model=body.get("model", payload["model"]),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            usd_cost=None,  # Anthropic does not report a USD figure per call.
        )
        result = AIResponse(
            text=text,
            stop_reason=body.get("stop_reason", "unknown"),
            cost=cost,
            request_id=resp.headers.get("request-id"),
        )
        logger.info(
            "ai_completion",
            provider=self.provider,
            model=cost.model,
            input_tokens=cost.input_tokens,
            output_tokens=cost.output_tokens,
            stop_reason=result.stop_reason,
        )
        return result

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
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        base_system = (
            (system + "\n\n") if system else ""
        ) + (
            "You MUST reply with a single JSON object that validates against "
            f"this JSON Schema. Reply with ONLY the JSON — no prose, no code fences.\n\n"
            f"{schema_json}"
        )

        attempt_messages = list(messages)
        last_error: Exception | None = None

        for attempt in range(max_repair_attempts + 1):
            response = await self.complete(
                attempt_messages,
                model=model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=base_system,
            )
            raw = _strip_code_fence(response.text).strip()
            try:
                parsed_json = json.loads(raw)
                parsed = schema.model_validate(parsed_json)
                return parsed, AIResponse(
                    text=response.text,
                    stop_reason=response.stop_reason,
                    cost=response.cost,
                    request_id=response.request_id,
                    structured=parsed_json,
                )
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
                logger.warning(
                    "structured_parse_failed",
                    attempt=attempt,
                    error_type=type(exc).__name__,
                )
                attempt_messages = [
                    *messages,
                    Message(role="assistant", content=response.text),
                    Message(
                        role="user",
                        content=(
                            "Your previous reply did not parse against the schema. "
                            f"Error: {exc}. Reply again with ONLY valid JSON that matches the schema."
                        ),
                    ),
                ]

        raise StructuredOutputError(
            f"model output failed to validate after {max_repair_attempts + 1} attempts: {last_error}"
        )

    async def aclose(self) -> None:
        await self._http.aclose()


def _extract_text(body: dict) -> str:
    content = body.get("content", [])
    chunks: list[str] = []
    for block in content:
        if block.get("type") == "text":
            chunks.append(block.get("text", ""))
    return "".join(chunks)


_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def _strip_code_fence(text: str) -> str:
    """Models sometimes wrap JSON in ```json``` fences even when told not to."""
    match = _FENCE_RE.match(text.strip())
    return match.group(1) if match else text
