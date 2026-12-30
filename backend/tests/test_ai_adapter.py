"""AI-adapter tests.

Two tiers:
- Contract tests use a fake httpx transport — they run on every CI
  and verify the adapter's behaviour (payload shape, cost accounting,
  structured retry) without touching the network.
- One live test marked ``live`` runs only when ANTHROPIC_API_KEY is
  present AND looks real. It pays real money, so it stays off by default.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable

import httpx
import pytest
from pydantic import BaseModel

from app.ai import (
    AIAdapterError,
    AnthropicAdapter,
    Message,
    StructuredOutputError,
)


def _transport(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def _ok_response(text: str, *, input_tokens: int = 10, output_tokens: int = 20) -> dict:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-4-7",
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
    }


async def test_complete_sends_expected_payload_and_records_cost() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=_ok_response("hello"))

    async with httpx.AsyncClient(transport=_transport(handler)) as http:
        adapter = AnthropicAdapter(api_key="sk-ant-test", http_client=http)
        reply = await adapter.complete(
            [Message(role="user", content="hi")],
            max_tokens=64,
            system="be brief",
        )

    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["headers"]["x-api-key"] == "sk-ant-test"
    assert seen["headers"]["anthropic-version"] == "2023-06-01"
    assert seen["body"]["system"] == "be brief"
    assert seen["body"]["messages"] == [{"role": "user", "content": "hi"}]
    assert seen["body"]["max_tokens"] == 64

    assert reply.text == "hello"
    assert reply.stop_reason == "end_turn"
    assert reply.cost.provider == "anthropic"
    assert reply.cost.input_tokens == 10
    assert reply.cost.output_tokens == 20


async def test_complete_raises_without_api_key() -> None:
    adapter = AnthropicAdapter(api_key=None)
    with pytest.raises(AIAdapterError, match="ANTHROPIC_API_KEY"):
        await adapter.complete([Message(role="user", content="hi")])


async def test_complete_raises_on_http_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"type": "error", "error": {"message": "rate limited"}})

    async with httpx.AsyncClient(transport=_transport(handler)) as http:
        adapter = AnthropicAdapter(api_key="sk-ant-test", http_client=http)
        with pytest.raises(AIAdapterError, match="429"):
            await adapter.complete([Message(role="user", content="hi")])


class Verdict(BaseModel):
    confidence: float
    reason: str


async def test_structured_output_retries_once_then_succeeds() -> None:
    calls: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 1:
            return httpx.Response(200, json=_ok_response("not even JSON"))
        return httpx.Response(
            200,
            json=_ok_response('{"confidence": 0.8, "reason": "the test fixture said so"}'),
        )

    async with httpx.AsyncClient(transport=_transport(handler)) as http:
        adapter = AnthropicAdapter(api_key="sk-ant-test", http_client=http)
        parsed, response = await adapter.complete_structured(
            [Message(role="user", content="judge")],
            Verdict,
        )

    assert isinstance(parsed, Verdict)
    assert parsed.confidence == 0.8
    assert response.structured == {"confidence": 0.8, "reason": "the test fixture said so"}
    assert len(calls) == 2
    # Retry payload must contain the error-correcting user turn.
    retry_last = calls[1]["messages"][-1]
    assert retry_last["role"] == "user"
    assert "did not parse" in retry_last["content"]


async def test_structured_output_gives_up_after_max_attempts() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_ok_response("still not JSON"))

    async with httpx.AsyncClient(transport=_transport(handler)) as http:
        adapter = AnthropicAdapter(api_key="sk-ant-test", http_client=http)
        with pytest.raises(StructuredOutputError):
            await adapter.complete_structured(
                [Message(role="user", content="judge")],
                Verdict,
                max_repair_attempts=1,
            )


async def test_structured_output_accepts_code_fenced_json() -> None:
    fenced = "```json\n{\"confidence\": 0.5, \"reason\": \"fenced\"}\n```"

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_ok_response(fenced))

    async with httpx.AsyncClient(transport=_transport(handler)) as http:
        adapter = AnthropicAdapter(api_key="sk-ant-test", http_client=http)
        parsed, _ = await adapter.complete_structured(
            [Message(role="user", content="judge")],
            Verdict,
        )

    assert parsed.confidence == 0.5


_LIVE_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
_LIVE_KEY_REAL = _LIVE_KEY.startswith("sk-ant-api") and len(_LIVE_KEY) > 40


@pytest.mark.skipif(
    not _LIVE_KEY_REAL,
    reason="ANTHROPIC_API_KEY not set to a real sk-ant-api... value",
)
async def test_live_round_trip_against_anthropic() -> None:
    adapter = AnthropicAdapter()
    try:
        reply = await adapter.complete(
            [Message(role="user", content="Reply with exactly: ok")],
            max_tokens=8,
        )
    finally:
        await adapter.aclose()
    assert reply.cost.input_tokens > 0
    assert reply.cost.output_tokens > 0
    assert len(reply.text.strip()) > 0
