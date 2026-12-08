"""WebSocket actions for rooms and games.

They call exactly the same services as the REST endpoints, so validation, locking,
idempotency and secrecy rules are identical whichever transport a client uses.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select

from app.core.errors import NotAuthenticated, NotFound
from app.db.redis import get_redis_client
from app.db.session import get_sessionmaker
from app.models import GameParticipant, GameSession, User
from app.repositories.users import get_with_profile
from app.schemas.multiplayer import AnswerIn, AskIn, FinalGuessIn, SelectIn
from app.services.multiplayer import engine, matchmaking
from app.services.multiplayer import rooms as rooms_service
from app.services.multiplayer.notify import notify_game, notify_room
from app.services.multiplayer.projection import project_for
from app.websocket.events import publish
from app.websocket.handlers import on_connect_hook, on_disconnect_hook, register


def _session_id(data: dict[str, Any]) -> uuid.UUID:
    try:
        return uuid.UUID(str(data.get("session_id")))
    except ValueError as exc:
        raise NotFound("Game not found.", code="game_not_found") from exc


async def _user(db, user_id: uuid.UUID) -> User:
    user = await get_with_profile(db, user_id)
    if user is None or not user.is_active:
        raise NotAuthenticated()
    return user


async def _active_session(db, user_id: uuid.UUID) -> uuid.UUID | None:
    row = (await db.execute(select(GameSession.id).join(
        GameParticipant, GameParticipant.session_id == GameSession.id).where(
        GameParticipant.user_id == user_id, GameParticipant.left_at.is_(None),
        GameSession.status.in_(engine.ACTIVE_STATUSES)))).first()
    return row.id if row else None


@register("room.sync")
async def room_sync(user_id: uuid.UUID, _data: dict[str, Any]) -> dict | None:
    async with get_sessionmaker()() as db:
        room = await rooms_service.current_room(db, user_id)
        if room is None:
            return None
        return (await rooms_service.room_view(db, get_redis_client(), room, user_id)).model_dump(mode="json")


@register("game.sync")
async def game_sync(user_id: uuid.UUID, data: dict[str, Any]) -> dict | None:
    async with get_sessionmaker()() as db:
        session_id = _session_id(data) if data.get("session_id") else await _active_session(db, user_id)
        if session_id is None:
            return None
        return (await project_for(db, get_redis_client(), session_id, user_id)).model_dump(mode="json")


@register("game.select")
async def game_select(user_id: uuid.UUID, data: dict[str, Any]) -> dict:
    session_id, body = _session_id(data), SelectIn.model_validate(data.get("payload") or {})
    async with get_sessionmaker()() as db:
        session = await engine.select_footballer(db, session_id, await _user(db, user_id), body.player_id)
    await notify_game(get_redis_client(), session_id)
    return {"version": session.version}


@register("game.ask")
async def game_ask(user_id: uuid.UUID, data: dict[str, Any]) -> dict:
    session_id, body = _session_id(data), AskIn.model_validate(data.get("payload") or {})
    async with get_sessionmaker()() as db:
        session, question = await engine.ask_question(
            db, session_id, await _user(db, user_id), client_action_id=body.client_action_id,
            template_code=body.template_code, param=body.param, free_text=body.text)
        status, room_id = session.status, session.room_id
    await notify_game(get_redis_client(), session_id)
    if status == "completed":
        await notify_room(get_redis_client(), room_id)
    return {"version": session.version, "question_id": str(question.id)}


@register("game.answer")
async def game_answer(user_id: uuid.UUID, data: dict[str, Any]) -> dict:
    session_id, body = _session_id(data), AnswerIn.model_validate(data.get("payload") or {})
    try:
        question_id = uuid.UUID(str(data.get("question_id")))
    except ValueError as exc:
        raise NotFound("Question not found.", code="question_not_found") from exc
    async with get_sessionmaker()() as db:
        session = await engine.answer_question(db, session_id, await _user(db, user_id), question_id, body.value)
        status, room_id = session.status, session.room_id
    await notify_game(get_redis_client(), session_id)
    if status == "completed":
        await notify_room(get_redis_client(), room_id)
    return {"version": session.version}


@register("game.guess")
async def game_guess(user_id: uuid.UUID, data: dict[str, Any]) -> dict:
    session_id, body = _session_id(data), FinalGuessIn.model_validate(data.get("payload") or {})
    async with get_sessionmaker()() as db:
        session, guess = await engine.final_guess(
            db, session_id, await _user(db, user_id), client_action_id=body.client_action_id,
            player_id=body.player_id, name=body.name)
        status, room_id, correct = session.status, session.room_id, guess.is_correct
    await notify_game(get_redis_client(), session_id)
    if status == "completed":
        await notify_room(get_redis_client(), room_id)
    return {"version": session.version, "correct": correct}


@on_connect_hook
async def push_current_state(user_id: uuid.UUID) -> None:
    """After (re)connecting, send the room and game state so the client can resync."""
    redis = get_redis_client()
    async with get_sessionmaker()() as db:
        room = await rooms_service.current_room(db, user_id)
        if room is not None:
            view = await rooms_service.room_view(db, redis, room, user_id)
            await publish(redis, [user_id], "room.state", view.model_dump(mode="json"))
        session_id = await _active_session(db, user_id)
        if session_id is not None:
            state = await project_for(db, redis, session_id, user_id)
            await publish(redis, [user_id], "game.state", state.model_dump(mode="json"))
    if room is not None:  # others see this player come online
        await notify_room(redis, room.id)


@on_disconnect_hook
async def leave_queue_on_disconnect(user_id: uuid.UUID) -> None:
    """A player who closes the app should not be matched into a game they cannot play."""
    async with get_sessionmaker()() as db:
        await matchmaking.leave_queue(db, get_redis_client(), user_id)
        room = await rooms_service.current_room(db, user_id)
    if room is not None:
        await notify_room(get_redis_client(), room.id)
