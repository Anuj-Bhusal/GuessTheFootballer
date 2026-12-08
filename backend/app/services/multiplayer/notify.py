"""Pushing room and game state to connected clients.

Each participant receives *their own* projection; nothing is broadcast. Notifications are
best-effort: clients also resync with ``GET`` (or ``game.sync``) after reconnecting.
"""

from __future__ import annotations

import uuid

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import get_sessionmaker
from app.models import Room
from app.services.multiplayer import rooms as rooms_service
from app.services.multiplayer.projection import load_snapshot, project
from app.websocket.events import publish, publish_many

log = get_logger(__name__)


async def notify_game(redis: Redis | None, session_id: uuid.UUID, db: AsyncSession | None = None) -> None:
    if redis is None:
        return
    try:
        if db is None:
            async with get_sessionmaker()() as fresh:
                await _notify_game(fresh, redis, session_id)
        else:
            await _notify_game(db, redis, session_id)
    except Exception as exc:  # noqa: BLE001 - never fail the action because a push failed
        log.warning("notify_game_failed", session_id=str(session_id), error_type=type(exc).__name__)


async def _notify_game(db: AsyncSession, redis: Redis, session_id: uuid.UUID) -> None:
    snap = await load_snapshot(db, redis, session_id)
    events = []
    for participant in snap.participants:
        state = await project(db, snap, participant.user_id)
        events.append((participant.user_id, "game.state", state.model_dump(mode="json")))
    await publish_many(redis, events)


async def notify_room(redis: Redis | None, room_id: uuid.UUID, *, removed: list[uuid.UUID] | None = None,
                      reason: str = "left", db: AsyncSession | None = None) -> None:
    if redis is None:
        return
    try:
        if db is None:
            async with get_sessionmaker()() as fresh:
                await _notify_room(fresh, redis, room_id, removed or [], reason)
        else:
            await _notify_room(db, redis, room_id, removed or [], reason)
    except Exception as exc:  # noqa: BLE001
        log.warning("notify_room_failed", room_id=str(room_id), error_type=type(exc).__name__)


async def _notify_room(db: AsyncSession, redis: Redis, room_id: uuid.UUID, removed: list[uuid.UUID],
                       reason: str) -> None:
    room = await db.get(Room, room_id, populate_existing=True)
    if room is None:
        return
    members = await rooms_service.members_of(db, room_id)
    events = []
    for member in members:
        view = await rooms_service.room_view(db, redis, room, member.user_id)
        events.append((member.user_id, "room.state", view.model_dump(mode="json")))
    await publish_many(redis, events)
    if removed:
        await publish(redis, removed, "room.left", {"room_id": str(room_id), "reason": reason})
