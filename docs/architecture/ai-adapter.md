# AI adapter contract

**Status:** Phase 2 draft. Enforces CLAUDE.md §6 "AI adapter" rules.

## Why an adapter

- No module imports a provider SDK directly. Everything goes through `backend/app/ai`.
- Providers can be swapped per-call or per-tenant.
- Deterministic tools keep working if the provider is down.
- Token and cost tracking is centralised.

## Interface (Python, illustrative)

```python
class ChatCompletionRequest(BaseModel):
    task: Literal["investigate", "repair_plan", "repair_patch", "test_gen",
                  "summarize", "copilot", "explain"]
    messages: list[Message]            # role + content
    tools: list[ToolSpec] | None
    schema: type[BaseModel] | None      # structured output target
    max_tokens: int
    temperature: float = 0.0
    timeout_s: int = 60
    tenant_id: UUID
    project_id: UUID | None
    correlation_id: str

class ChatCompletionResponse(BaseModel):
    model: str                          # which model was actually used
    provider: str                       # e.g., "anthropic"
    output: Any                         # typed when `schema` provided
    tool_calls: list[ToolCall]
    usage: Usage                        # in/out tokens, cost in USD
    latency_ms: int
    attempts: int
    fallback_used: bool

class AIAdapter(Protocol):
    async def complete(self, req: ChatCompletionRequest) -> ChatCompletionResponse: ...
    async def embed(self, req: EmbedRequest) -> EmbedResponse: ...
```

## Required behaviours

1. **Structured outputs.** When `schema` is set, the adapter validates the response against it. On validation failure, retry once with a repair prompt that quotes the failure, then give up (`fallback_used=true`).
2. **Timeouts.** Enforced in the adapter, not optional.
3. **Retries.** Exponential backoff on transient errors (HTTP 429/5xx, network). Max 3 attempts. **Never retry on 4xx validation errors.**
4. **Token / cost tracking.** Every response records `usage`; a job's total is aggregated at job close.
5. **Fallback.** If the configured provider fails after retries and a fallback is configured, use it. Record `fallback_used=true`. If no fallback, return a typed `AIUnavailable` error — callers handle degradation.
6. **Tenant isolation.** `tenant_id` is passed into any logs and never into provider payloads unless the provider instance is tenant-pinned (not planned for Phase 5).
7. **No silent prompt injection carriers.** Repository content is wrapped in a typed `RepositoryExcerpt` block that the system prompt labels as untrusted; see `docs/security/prompt-injection.md`.

## Provider registration

```python
registry = ProviderRegistry()
registry.register("anthropic", AnthropicProvider(api_key=..., default_model="claude-opus-4-7"))
registry.register("openai",    OpenAIProvider(api_key=...))
registry.register("ollama",    OllamaProvider(base_url=...))
```

Selection: per request via `task` → config mapping, with overrides per project (for research reproducibility).

## Deterministic-tool guarantee

Every module names, in its spec:

- Which steps are *deterministic* (AST parse, test runner, scanner, DB query).
- Which steps are *model-assisted* (hypothesis ranking, explanation, generation).

If the model is unavailable, the deterministic steps still run and the UI shows a degraded state rather than failing.

## Logging

For every call the adapter emits a structured log record with:

```
{ ts, tenant_id, project_id, correlation_id, task, provider, model,
  in_tokens, out_tokens, cost_usd, latency_ms, attempts, fallback_used,
  http_status }
```

Prompts and completions are **not** logged by default. A tenant-level flag allows prompt+completion capture for debugging into an encrypted store with a short retention; the UI surfaces that this is on.

## Not in the adapter

- No RAG orchestration — retrievers are their own thing and pass excerpts in `messages`.
- No agent loop — the Investigation Engine and Repair Engine own their loops.
- No tool execution — tools are executed by the caller using the `tool_calls` from the response.
