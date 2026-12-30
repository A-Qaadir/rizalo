"""Shared async Redis client used for jobs, rate-limits, caches."""

from redis.asyncio import Redis

from app.config import get_settings

_settings = get_settings()
redis: Redis = Redis.from_url(_settings.redis_url, decode_responses=True)
