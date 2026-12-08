"""Publishing realtime events.

Any process (API instance or worker) publishes to a single Redis channel; every API
instance relays messages to the WebSocket connections it holds for the addressed users.
Payloads are always computed *per recipient* by the caller, so a secret never travels
to a user who is not allowed to see it.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterable
from typing import Any

import orjson
from redis.asyncio import Redis

EVENTS_CHANNEL = "gtf:events"


def encode_event(event_type: str, data: Any) -> dict[str, Any]:
    return {"type": event_type, "data": data, "ts": int(time.time() * 1000)}


def _default(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    raise TypeError


async def publish(redis: Redis, user_ids: Iterable[uuid.UUID], event_type: str, data: Any) -> None:
    targets = [str(u) for u in user_ids]
    if not targets:
        return
    message = {"user_ids": targets, "event": encode_event(event_type, data)}
    await redis.publish(EVENTS_CHANNEL, orjson.dumps(message, default=_default))


async def publish_many(redis: Redis, events: list[tuple[uuid.UUID, str, Any]]) -> None:
    """Publish several per-user events in one round trip."""
    if not events:
        return
    async with redis.pipeline(transaction=False) as pipe:
        for user_id, event_type, data in events:
            message = {"user_ids": [str(user_id)], "event": encode_event(event_type, data)}
            pipe.publish(EVENTS_CHANNEL, orjson.dumps(message, default=_default))
        await pipe.execute()
