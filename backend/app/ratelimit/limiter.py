"""Per-tenant rate limiting.

Two concrete limiters behind one protocol:

- InMemoryLimiter \u2014 process-local token bucket. Fine for single-
  replica dev and deterministic unit tests.
- RedisLimiter    \u2014 INCR + EXPIRE fixed-window counter. Survives a
  replica restart and shares budget across replicas. Enabled by
  config when more than one replica is deployed.

Both expose the same `check(key, limit, per_seconds) -> Decision`
surface so the FastAPI dependency doesn't care which is wired.

The limiter never raises on backend outages \u2014 that would turn a
Redis blip into a 500 on every write. Instead `check()` fails OPEN
(allows the request), logs a warning, and the request proceeds. A
rate limit that accidentally blocks legitimate traffic is worse
than one that briefly allows a few extra requests.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Protocol

import structlog

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Decision:
    allowed: bool
    remaining: int
    retry_after_seconds: float
    limit: int


class Limiter(Protocol):
    def check(self, key: str, *, limit: int, per_seconds: int) -> Decision: ...


class InMemoryLimiter:
    """Token bucket: `limit` tokens refill over `per_seconds`.

    State lives in a dict guarded by a threading.Lock \u2014 FastAPI's
    default sync endpoints run on a worker thread pool, so a thread
    lock is enough. Not safe across processes; use RedisLimiter for
    that."""

    def __init__(self) -> None:
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, *, limit: int, per_seconds: int) -> Decision:
        if limit <= 0 or per_seconds <= 0:
            raise ValueError("limit and per_seconds must be positive")
        now = time.monotonic()
        refill_rate = limit / per_seconds  # tokens per second
        with self._lock:
            tokens, last = self._buckets.get(key, (float(limit), now))
            # Refill since last check, clamped to limit.
            tokens = min(float(limit), tokens + (now - last) * refill_rate)
            if tokens >= 1.0:
                tokens -= 1.0
                self._buckets[key] = (tokens, now)
                return Decision(
                    allowed=True,
                    remaining=int(tokens),
                    retry_after_seconds=0.0,
                    limit=limit,
                )
            # Not enough budget; compute time until one token refills.
            retry = (1.0 - tokens) / refill_rate
            self._buckets[key] = (tokens, now)
            return Decision(
                allowed=False, remaining=0, retry_after_seconds=retry, limit=limit
            )

    # Test hook: forget all buckets. Not part of the Limiter protocol.
    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


class RedisLimiter:
    """Fixed-window counter via Redis INCR + EXPIRE.

    The window is `per_seconds` seconds wide; every tenant lands in
    the same window per clock-aligned bucket. Edge spikes at window
    boundaries are the known trade-off versus a true sliding window
    \u2014 kept for simplicity: INCR is atomic, EXPIRE is idempotent, no
    Lua script needed.
    """

    def __init__(self, client) -> None:
        # `client` is a redis.Redis (sync) — the async client in
        # app.redis_client is for FastAPI async paths; this limiter
        # runs in a sync dependency, so it uses the sync client.
        self._redis = client

    def check(self, key: str, *, limit: int, per_seconds: int) -> Decision:
        bucket = int(time.time()) // per_seconds
        full_key = f"rl:{key}:{bucket}"
        try:
            current = self._redis.incr(full_key)
            if current == 1:
                self._redis.expire(full_key, per_seconds)
        except Exception as exc:  # noqa: BLE001 \u2014 fail open
            logger.warning("rate_limit_backend_failed", error=str(exc), key=key)
            return Decision(allowed=True, remaining=limit, retry_after_seconds=0.0, limit=limit)

        if current <= limit:
            return Decision(
                allowed=True,
                remaining=max(0, limit - int(current)),
                retry_after_seconds=0.0,
                limit=limit,
            )
        # Window still has (bucket+1)*per_seconds - now to run.
        retry = max(1.0, ((bucket + 1) * per_seconds) - time.time())
        return Decision(
            allowed=False, remaining=0, retry_after_seconds=retry, limit=limit
        )
