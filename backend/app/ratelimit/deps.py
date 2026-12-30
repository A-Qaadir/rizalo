"""FastAPI dependencies for rate limiting.

One process-wide singleton Limiter so bucket state is shared across
requests. Switchable at import time between InMemoryLimiter (default)
and RedisLimiter (when settings.redis_rate_limit is enabled).
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request

from app.ratelimit.limiter import Decision, InMemoryLimiter, Limiter, RedisLimiter
from app.tenancy import Principal, get_principal

# Default: in-memory. app.main (or a test) may swap this for a
# RedisLimiter via set_limiter() before the first request.
_limiter: Limiter = InMemoryLimiter()


def set_limiter(new: Limiter) -> None:
    global _limiter
    _limiter = new


def get_limiter() -> Limiter:
    return _limiter


def _raise_429(decision: Decision) -> None:
    raise HTTPException(
        status_code=429,
        detail=f"rate limit exceeded ({decision.limit}/window)",
        headers={
            "Retry-After": str(max(1, int(decision.retry_after_seconds))),
            "X-RateLimit-Limit": str(decision.limit),
            "X-RateLimit-Remaining": "0",
        },
    )


def rate_limit(limit: int = 120, per_seconds: int = 60):
    """Factory for a dependency bound to a specific budget. Call it at
    router-registration time: `Depends(rate_limit(limit=60, per_seconds=60))`.
    Keyed on the authenticated tenant_id; a caller holding no principal
    (i.e. unauth) would already be refused earlier in the chain."""

    def _dep(
        request: Request,
        principal: Principal = Depends(get_principal),
    ) -> None:
        decision = _limiter.check(
            f"tenant:{principal.tenant_id}:{request.url.path}",
            limit=limit,
            per_seconds=per_seconds,
        )
        if not decision.allowed:
            _raise_429(decision)

    return _dep


def rate_limit_by_key(key: str, *, limit: int, per_seconds: int) -> None:
    """Imperative form: callers that compute the key themselves
    (e.g. the OTLP ingest endpoint, which keys by ingest key rather
    than by principal) call this inside the handler."""
    decision = _limiter.check(key, limit=limit, per_seconds=per_seconds)
    if not decision.allowed:
        _raise_429(decision)
