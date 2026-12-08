"""Per-instance WebSocket connection registry + Redis relay + presence tracking."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections import defaultdict

import orjson
from redis.asyncio import Redis
from starlette.websockets import WebSocket, WebSocketState

from app.core.logging import get_logger
from app.websocket.events import EVENTS_CHANNEL

log = get_logger(__name__)

PRESENCE_TTL_SECONDS = 90


def presence_key(user_id: uuid.UUID) -> str:
    return f"presence:{user_id}"


async def is_online(redis: Redis, user_id: uuid.UUID) -> bool:
    value = await redis.get(presence_key(user_id))
    return bool(value and int(value) > 0)


async def online_users(redis: Redis, user_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not user_ids:
        return set()
    values = await redis.mget([presence_key(u) for u in user_ids])
    return {u for u, v in zip(user_ids, values, strict=True) if v and int(v) > 0}


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, set[WebSocket]] = defaultdict(set)
        self._redis: Redis | None = None
        self._listener: asyncio.Task | None = None

    @property
    def connection_count(self) -> int:
        return sum(len(s) for s in self._connections.values())

    async def start(self, redis: Redis) -> None:
        self._redis = redis
        self._listener = asyncio.create_task(self._listen(), name="ws-relay")

    async def stop(self) -> None:
        if self._listener:
            self._listener.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._listener
        self._listener = None
        for sockets in list(self._connections.values()):
            for ws in list(sockets):
                with contextlib.suppress(Exception):
                    await ws.close(code=1001)
        self._connections.clear()

    async def connect(self, user_id: uuid.UUID, websocket: WebSocket) -> None:
        self._connections[user_id].add(websocket)
        if self._redis is not None:
            async with self._redis.pipeline(transaction=True) as pipe:
                pipe.incr(presence_key(user_id))
                pipe.expire(presence_key(user_id), PRESENCE_TTL_SECONDS)
                await pipe.execute()

    async def heartbeat(self, user_id: uuid.UUID) -> None:
        if self._redis is not None:
            await self._redis.expire(presence_key(user_id), PRESENCE_TTL_SECONDS)

    async def disconnect(self, user_id: uuid.UUID, websocket: WebSocket) -> bool:
        """Unregister a socket. Returns True when the user has no connections left anywhere."""
        sockets = self._connections.get(user_id)
        if sockets is not None:
            sockets.discard(websocket)
            if not sockets:
                self._connections.pop(user_id, None)
        if self._redis is None:
            return True
        remaining = await self._redis.decr(presence_key(user_id))
        if remaining <= 0:
            await self._redis.delete(presence_key(user_id))
            return True
        return False

    async def send_local(self, user_id: uuid.UUID, event: dict) -> None:
        for ws in list(self._connections.get(user_id, ())):
            if ws.application_state != WebSocketState.CONNECTED:
                continue
            try:
                await ws.send_text(orjson.dumps(event).decode())
            except Exception:  # noqa: BLE001 - a dead socket is cleaned up by its own handler
                log.debug("ws_send_failed", user_id=str(user_id))

    async def _listen(self) -> None:
        assert self._redis is not None
        while True:
            pubsub = self._redis.pubsub(ignore_subscribe_messages=True)
            try:
                await pubsub.subscribe(EVENTS_CHANNEL)
                async for message in pubsub.listen():
                    if message.get("type") != "message":
                        continue
                    try:
                        payload = orjson.loads(message["data"])
                    except orjson.JSONDecodeError:
                        continue
                    event = payload.get("event")
                    for raw_id in payload.get("user_ids", []):
                        user_id = uuid.UUID(raw_id)
                        if user_id in self._connections:
                            await self.send_local(user_id, event)
            except asyncio.CancelledError:
                with contextlib.suppress(Exception):
                    await pubsub.aclose()
                raise
            except Exception as exc:  # noqa: BLE001 - reconnect after Redis hiccups
                log.warning("ws_relay_error", error_type=type(exc).__name__)
                with contextlib.suppress(Exception):
                    await pubsub.aclose()
                await asyncio.sleep(1)


connection_manager = ConnectionManager()
