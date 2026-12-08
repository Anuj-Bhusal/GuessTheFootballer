"""Worker jobs that drive multiplayer games: deadlines, matchmaking, idle rooms."""

from __future__ import annotations

from app.core.logging import get_logger
from app.db.redis import get_redis_client
from app.db.session import get_sessionmaker
from app.services.multiplayer import engine, matchmaking
from app.services.multiplayer import rooms as rooms_service
from app.services.multiplayer.notify import notify_game, notify_room
from app.websocket.events import publish

log = get_logger("worker.games")


async def game_ticker() -> None:
    """Apply expired deadlines: auto-selection, turn timeouts, unanswered questions."""
    redis = get_redis_client()
    async with get_sessionmaker()() as db:
        due = await engine.due_sessions(db)
    for session_id in due:
        async with get_sessionmaker()() as db:
            try:
                changed = await engine.handle_timeout(db, session_id)
            except Exception as exc:  # one broken game must not stop the others
                await db.rollback()
                log.exception("game_timeout_failed", session_id=str(session_id), error_type=type(exc).__name__)
                continue
            session = await db.get(engine.GameSession, session_id) if changed else None
        if changed:
            await notify_game(redis, session_id)
            if session is not None and session.status == "completed":
                await notify_room(redis, session.room_id)


async def matchmaker() -> None:
    redis = get_redis_client()
    async with get_sessionmaker()() as db:
        expired = await matchmaking.expire_tickets(db, redis)
        matches = await matchmaking.run_matchmaker(db, redis)
    if expired:
        await publish(redis, expired, "matchmaking.expired", {"reason": "timeout"})
    for room_id, session_id, user_ids in matches:
        await publish(redis, user_ids, "matchmaking.matched", {"room_id": str(room_id), "session_id": str(session_id)})
        await notify_room(redis, room_id)
        await notify_game(redis, session_id)


async def expire_rooms() -> None:
    redis = get_redis_client()
    async with get_sessionmaker()() as db:
        released = await rooms_service.expire_idle_rooms(db)
    for room_id, user_ids in released:
        await publish(redis, user_ids, "room.left", {"room_id": str(room_id), "reason": "expired"})
