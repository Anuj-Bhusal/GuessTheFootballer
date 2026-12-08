"""Redis fixed-window rate limiting, shared by all backend instances."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Literal

from fastapi import Depends, Request
from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.errors import RateLimited
from app.db.redis import get_redis
from app.models import User
from app.security.deps import get_current_user_optional


def client_ip(request: Request) -> str:
    # Uvicorn's --proxy-headers populates request.client from X-Forwarded-For behind a trusted proxy.
    return request.client.host if request.client else "unknown"


async def hit(redis: Redis, key: str, limit: int, window_seconds: int) -> None:
    """Count one hit for ``key``; raise RateLimited when the window budget is exhausted."""
    if not get_settings().rate_limit_enabled:
        return
    window = int(time.time() // window_seconds)
    redis_key = f"rl:{key}:{window}"
    async with redis.pipeline(transaction=True) as pipe:
        pipe.incr(redis_key)
        pipe.expire(redis_key, window_seconds + 1)
        count, _ = await pipe.execute()
    if count > limit:
        retry_after = window_seconds - int(time.time() % window_seconds)
        raise RateLimited(details={"retry_after": max(retry_after, 1)})


def rate_limit(name: str, limit: int, window_seconds: int = 60,
               by: Literal["ip", "user"] = "ip") -> Callable[..., Awaitable[None]]:
    """FastAPI dependency factory, e.g. ``dependencies=[Depends(rate_limit("login", 10))]``.

    ``by="user"`` limits per authenticated account (falling back to IP for anonymous callers).
    """

    async def dependency(
        request: Request,
        redis: Redis = Depends(get_redis),
        user: User | None = Depends(get_current_user_optional),
    ) -> None:
        identity = f"u:{user.id}" if by == "user" and user is not None else f"ip:{client_ip(request)}"
        await hit(redis, f"{name}:{identity}", limit, window_seconds)

    return dependency
