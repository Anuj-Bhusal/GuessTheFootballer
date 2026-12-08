"""Recent-activity markers that let the periodic jobs skip database work when nobody plays.

Free database tiers (Neon) bill compute while the database is awake and put it to sleep
after a few idle minutes. Jobs that query every second would keep it awake around the
clock, so they first check these cheap Redis markers, which every API request (``SITE``)
and every multiplayer request or WebSocket action (``MULTIPLAYER``) refreshes.

If Redis loses the markers (e.g. a restart), the next request sets them again; clients of
a running game poll it every few seconds, so its timers resume almost at once.
"""

from __future__ import annotations

from fastapi import Depends
from redis.asyncio import Redis

from app.db.redis import get_redis

SITE = "activity:site"
MULTIPLAYER = "activity:multiplayer"
SITE_TTL_SECONDS = 15 * 60
MULTIPLAYER_TTL_SECONDS = 30 * 60


async def touch(redis: Redis, key: str, ttl_seconds: int) -> None:
    await redis.set(key, "1", ex=ttl_seconds)


async def is_active(redis: Redis, key: str) -> bool:
    return bool(await redis.exists(key))


async def mark_site_activity(redis: Redis = Depends(get_redis)) -> None:
    """FastAPI dependency for every API request."""
    await touch(redis, SITE, SITE_TTL_SECONDS)


async def mark_multiplayer_activity(redis: Redis = Depends(get_redis)) -> None:
    """FastAPI dependency for rooms, matchmaking and game endpoints."""
    await touch(redis, MULTIPLAYER, MULTIPLAYER_TTL_SECONDS)
