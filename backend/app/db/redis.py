"""Redis client management."""

from __future__ import annotations

from redis.asyncio import Redis

from app.core.config import get_settings

_redis: Redis | None = None


def init_redis(url: str | None = None) -> Redis:
    global _redis
    _redis = Redis.from_url(url or get_settings().redis_url, decode_responses=True, health_check_interval=30)
    return _redis


def get_redis_client() -> Redis:
    if _redis is None:
        init_redis()
    assert _redis is not None
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
    _redis = None


async def get_redis() -> Redis:
    """FastAPI dependency."""
    return get_redis_client()
