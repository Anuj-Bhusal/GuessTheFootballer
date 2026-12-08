"""Private rooms: create, join by code or invite link, ready up, start."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.core.rate_limit import rate_limit
from app.db.redis import get_redis
from app.db.session import get_db
from app.models import Room, User
from app.schemas.common import ERROR_RESPONSES, Message
from app.schemas.multiplayer import RoomCreateIn, RoomJoinIn, RoomKickIn, RoomOut, RoomReadyIn, RoomUpdateIn
from app.security.deps import get_current_user
from app.services.activity import mark_multiplayer_activity
from app.services.multiplayer import rooms as rooms_service
from app.services.multiplayer.notify import notify_game, notify_room

router = APIRouter(prefix="/rooms", tags=["rooms"], responses=ERROR_RESPONSES,
                   dependencies=[Depends(mark_multiplayer_activity)])


async def _view(db: AsyncSession, redis: Redis, room: Room, user: User) -> RoomOut:
    return await rooms_service.room_view(db, redis, room, user.id)


@router.post("", response_model=RoomOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(rate_limit("room_create", 10, 300, by="user"))])
async def create_room(body: RoomCreateIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                      redis: Redis = Depends(get_redis)) -> RoomOut:
    room = await rooms_service.create_room(db, user, body.max_players)
    return await _view(db, redis, room, user)


@router.get("/current", response_model=RoomOut | None, summary="The room you are currently in, or null")
async def current_room(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                       redis: Redis = Depends(get_redis)) -> RoomOut | None:
    # Not being in a room is the normal case: `200 null`, not a 404 logged by the browser.
    room = await rooms_service.current_room(db, user.id)
    if room is None:
        return None
    return await _view(db, redis, room, user)


@router.post("/join", response_model=RoomOut,
             dependencies=[Depends(rate_limit("room_join_ip", 30, 60)),
                           Depends(rate_limit("room_join", 10, 60, by="user"))])
async def join_room(body: RoomJoinIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                    redis: Redis = Depends(get_redis)) -> RoomOut:
    """Join with a room code or an invite-link token. Wrong codes all give ``room_not_found``."""
    room = await rooms_service.join_room(db, user, code=body.code, invite_token=body.invite_token)
    await notify_room(redis, room.id)
    return await _view(db, redis, room, user)


@router.get("/{room_id}", response_model=RoomOut)
async def get_room(room_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                   redis: Redis = Depends(get_redis)) -> RoomOut:
    room = await db.get(Room, room_id)
    if room is None:
        raise NotFound("Room not found.", code="room_not_found")
    return await _view(db, redis, room, user)


@router.patch("/{room_id}", response_model=RoomOut)
async def update_room(room_id: uuid.UUID, body: RoomUpdateIn, user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> RoomOut:
    room = await rooms_service.update_room(db, user, room_id, body.max_players)
    await notify_room(redis, room.id)
    return await _view(db, redis, room, user)


@router.post("/{room_id}/ready", response_model=RoomOut,
             dependencies=[Depends(rate_limit("room_ready", 30, 60, by="user"))])
async def set_ready(room_id: uuid.UUID, body: RoomReadyIn, user: User = Depends(get_current_user),
                    db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> RoomOut:
    room = await rooms_service.set_ready(db, user, room_id, body.ready)
    await notify_room(redis, room.id)
    return await _view(db, redis, room, user)


@router.post("/{room_id}/leave", response_model=Message)
async def leave_room(room_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                     redis: Redis = Depends(get_redis)) -> Message:
    room, changed_session = await rooms_service.leave_room(db, user.id, room_id)
    if changed_session is not None:
        await notify_game(redis, changed_session)
    await notify_room(redis, room.id, removed=[user.id], reason="left")
    return Message(message="You left the room.")


@router.post("/{room_id}/kick", response_model=RoomOut)
async def kick(room_id: uuid.UUID, body: RoomKickIn, user: User = Depends(get_current_user),
               db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> RoomOut:
    room = await rooms_service.kick(db, user, room_id, body.user_id)
    await notify_room(redis, room.id, removed=[body.user_id], reason="kicked")
    return await _view(db, redis, room, user)


@router.post("/{room_id}/start", response_model=RoomOut,
             dependencies=[Depends(rate_limit("room_start", 10, 60, by="user"))])
async def start_game(room_id: uuid.UUID, response: Response, user: User = Depends(get_current_user),
                     db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> RoomOut:
    session_id = await rooms_service.start(db, user, room_id)
    await notify_game(redis, session_id)
    await notify_room(redis, room_id)
    response.headers["Location"] = f"/api/v1/games/{session_id}"
    room = await db.get(Room, room_id, populate_existing=True)
    return await _view(db, redis, room, user)
