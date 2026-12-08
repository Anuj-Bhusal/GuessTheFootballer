"""Private rooms (join by code or invite link) and the room view.

Room codes are 6 characters from a 31-symbol alphabet (~887 million codes), joining is
rate limited per user and IP, and every failure (unknown, closed, expired or matchmade
room) returns the same ``room_not_found`` error, so codes cannot be enumerated. Invite
tokens are 128-bit random values.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import timedelta

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, PermissionDenied
from app.core.game_config import get_game_config
from app.models import MatchmakingTicket, Room, RoomPlayer, User
from app.repositories.users import public_users
from app.schemas.multiplayer import RoomMemberOut, RoomOut
from app.services.multiplayer import engine
from app.websocket.manager import online_users

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ2345679"  # no 0/O, 1/I, 8/B look-alikes
CODE_LENGTH = 6


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def _ttl() -> timedelta:
    return timedelta(minutes=get_game_config().multiplayer.room_idle_ttl_minutes)


async def active_membership(db: AsyncSession, user_id: uuid.UUID) -> RoomPlayer | None:
    return (await db.execute(select(RoomPlayer).where(RoomPlayer.user_id == user_id,
                                                      RoomPlayer.left_at.is_(None)))).scalar_one_or_none()


async def members_of(db: AsyncSession, room_id: uuid.UUID) -> list[RoomPlayer]:
    return list((await db.execute(select(RoomPlayer).where(RoomPlayer.room_id == room_id,
                                                           RoomPlayer.left_at.is_(None))
                                  .order_by(RoomPlayer.seat).execution_options(populate_existing=True))).scalars())


async def lock_room(db: AsyncSession, room_id: uuid.UUID) -> Room:
    room = (await db.execute(select(Room).where(Room.id == room_id).with_for_update()
                             .execution_options(populate_existing=True))).scalar_one_or_none()
    if room is None:
        raise NotFound("Room not found.", code="room_not_found")
    return room


async def _ensure_free(db: AsyncSession, user_id: uuid.UUID) -> None:
    membership = await active_membership(db, user_id)
    if membership is not None:
        raise Conflict("You are already in a room. Leave it first.", code="already_in_room",
                       details={"room_id": str(membership.room_id)})
    queued = (await db.execute(select(MatchmakingTicket.id).where(
        MatchmakingTicket.user_id == user_id, MatchmakingTicket.status == "waiting"))).first()
    if queued is not None:
        raise Conflict("Leave the matchmaking queue first.", code="in_matchmaking")


async def create_room(db: AsyncSession, user: User, max_players: int) -> Room:
    await _ensure_free(db, user.id)
    for _ in range(10):
        code = new_code()
        if (await db.execute(select(Room.id).where(Room.code == code))).first() is None:
            break
    else:  # pragma: no cover - astronomically unlikely
        raise Conflict("Could not allocate a room code. Try again.", code="room_code_exhausted")
    room = Room(code=code, invite_token=secrets.token_urlsafe(16), owner_id=user.id, kind="private",
                status="open", max_players=max_players, expires_at=engine.now_utc() + _ttl())
    db.add(room)
    await db.flush()
    db.add(RoomPlayer(room_id=room.id, user_id=user.id, seat=0, is_ready=True))
    try:
        await db.commit()
    except IntegrityError as exc:  # concurrent create/join by the same user
        await db.rollback()
        raise Conflict("You are already in a room.", code="already_in_room") from exc
    return room


async def join_room(db: AsyncSession, user: User, *, code: str | None = None,
                    invite_token: str | None = None) -> Room:
    condition = Room.code == normalize_code(code) if code else Room.invite_token == invite_token
    room = (await db.execute(select(Room).where(condition).with_for_update()
                             .execution_options(populate_existing=True))).scalar_one_or_none()
    if room is None or room.kind != "private" or room.status in ("closed", "expired"):
        raise NotFound("Room not found. Check the code and try again.", code="room_not_found")
    members = await members_of(db, room.id)
    if any(m.user_id == user.id for m in members):
        return room  # already here: joining again is a no-op
    await _ensure_free(db, user.id)
    if room.status == "in_game":
        raise Conflict("A game is in progress in this room. Try again when it ends.", code="game_in_progress")
    if len(members) >= room.max_players:
        raise Conflict("This room is full.", code="room_full")
    taken = {m.seat for m in members}
    seat = next(i for i in range(5) if i not in taken)
    previous = (await db.execute(select(RoomPlayer).where(RoomPlayer.room_id == room.id,
                                                          RoomPlayer.user_id == user.id))).scalar_one_or_none()
    if previous is not None:  # rejoining after leaving
        previous.left_at = None
        previous.seat = seat
        previous.is_ready = False
        previous.joined_at = engine.now_utc()
    else:
        db.add(RoomPlayer(room_id=room.id, user_id=user.id, seat=seat, is_ready=False))
    room.expires_at = engine.now_utc() + _ttl()
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise Conflict("You are already in a room.", code="already_in_room") from exc
    return room


async def _require_member(db: AsyncSession, room_id: uuid.UUID, user_id: uuid.UUID) -> list[RoomPlayer]:
    members = await members_of(db, room_id)
    if not any(m.user_id == user_id for m in members):
        raise NotFound("Room not found.", code="room_not_found")
    return members


async def set_ready(db: AsyncSession, user: User, room_id: uuid.UUID, ready: bool) -> Room:
    room = await lock_room(db, room_id)
    members = await _require_member(db, room_id, user.id)
    if room.status != "open":
        raise Conflict("The game has already started.", code="room_not_open")
    next(m for m in members if m.user_id == user.id).is_ready = ready
    room.expires_at = engine.now_utc() + _ttl()
    await db.commit()
    return room


async def update_room(db: AsyncSession, user: User, room_id: uuid.UUID, max_players: int) -> Room:
    room = await lock_room(db, room_id)
    members = await _require_member(db, room_id, user.id)
    if room.owner_id != user.id:
        raise PermissionDenied("Only the room owner can change settings.", code="not_room_owner")
    if room.status != "open":
        raise Conflict("Settings cannot change during a game.", code="room_not_open")
    if max_players < len(members):
        raise Conflict("There are already more players in the room.", code="too_many_players")
    room.max_players = max_players
    await db.commit()
    return room


async def leave_room(db: AsyncSession, user_id: uuid.UUID, room_id: uuid.UUID) -> tuple[Room, uuid.UUID | None]:
    """Leave a room (forfeiting any running game). Returns (room, session id that changed)."""
    await _require_member(db, room_id, user_id)
    changed_session: uuid.UUID | None = None
    active = await engine.active_session_for_room(db, room_id)
    # Lock order: session first, then room.
    if active is not None and await engine.leave_game(db, active.id, user_id) is not None:
        changed_session = active.id
    room = await lock_room(db, room_id)
    members = await members_of(db, room_id)
    mine = next((m for m in members if m.user_id == user_id), None)
    if mine is None:
        await db.rollback()
        raise NotFound("Room not found.", code="room_not_found")
    mine.left_at = engine.now_utc()
    mine.is_ready = False
    remaining = [m for m in members if m.user_id != user_id]
    if not remaining:
        room.status = "closed"
    elif room.owner_id == user_id:
        new_owner = min(remaining, key=lambda m: m.seat)
        room.owner_id = new_owner.user_id
        new_owner.is_ready = True
    await db.commit()
    return room, changed_session


async def kick(db: AsyncSession, owner: User, room_id: uuid.UUID, target_id: uuid.UUID) -> Room:
    room = await lock_room(db, room_id)
    members = await _require_member(db, room_id, owner.id)
    if room.owner_id != owner.id:
        raise PermissionDenied("Only the room owner can remove players.", code="not_room_owner")
    if room.status != "open":
        raise Conflict("Players cannot be removed during a game.", code="room_not_open")
    target = next((m for m in members if m.user_id == target_id), None)
    if target is None or target_id == owner.id:
        raise NotFound("Player not found in this room.", code="member_not_found")
    target.left_at = engine.now_utc()
    target.is_ready = False
    await db.commit()
    return room


def _can_start(room: Room, members: list[RoomPlayer]) -> bool:
    mp = get_game_config().multiplayer
    return (room.status == "open" and mp.min_players <= len(members) <= mp.max_players
            and all(m.is_ready or m.user_id == room.owner_id for m in members))


async def start(db: AsyncSession, user: User, room_id: uuid.UUID) -> uuid.UUID:
    room = await lock_room(db, room_id)
    members = await _require_member(db, room_id, user.id)
    if room.owner_id != user.id:
        raise PermissionDenied("Only the room owner can start the game.", code="not_room_owner")
    if room.status != "open":
        raise Conflict("A game is already in progress.", code="room_not_open")
    if len(members) < get_game_config().multiplayer.min_players:
        raise Conflict("At least two players are needed.", code="not_enough_players")
    if not _can_start(room, members):
        raise Conflict("Everyone must be ready before the game starts.", code="players_not_ready")
    session = await engine.start_game(db, room, members)
    await db.commit()
    return session.id


async def current_room(db: AsyncSession, user_id: uuid.UUID) -> Room | None:
    membership = await active_membership(db, user_id)
    return await db.get(Room, membership.room_id, populate_existing=True) if membership else None


async def room_view(db: AsyncSession, redis: Redis | None, room: Room, viewer_id: uuid.UUID) -> RoomOut:
    members = await members_of(db, room.id)
    if not any(m.user_id == viewer_id for m in members):
        raise NotFound("Room not found.", code="room_not_found")
    users = await public_users(db, [m.user_id for m in members])
    online: set[uuid.UUID] = set()
    if redis is not None:
        try:
            online = await online_users(redis, [m.user_id for m in members])
        except Exception:  # noqa: BLE001 - presence is cosmetic
            online = set()
    active = await engine.active_session_for_room(db, room.id)
    last = await engine.last_session_for_room(db, room.id)
    return RoomOut(
        id=room.id, code=room.code, invite_token=room.invite_token, kind=room.kind, status=room.status,
        max_players=room.max_players, owner_id=room.owner_id,
        members=[RoomMemberOut(user=users[m.user_id], seat=m.seat, is_ready=m.is_ready or m.user_id == room.owner_id,
                               is_owner=m.user_id == room.owner_id, online=m.user_id in online) for m in members],
        active_session_id=active.id if active else None, last_session_id=last.id if last else None,
        can_start=_can_start(room, members), expires_at=room.expires_at,
    )


async def expire_idle_rooms(db: AsyncSession) -> list[tuple[uuid.UUID, list[uuid.UUID]]]:
    """Expire open rooms past their idle deadline. Returns (room id, released user ids)."""
    rooms = list((await db.execute(select(Room).where(Room.status == "open", Room.expires_at < engine.now_utc())
                                   .with_for_update(skip_locked=True).limit(200))).scalars())
    released = []
    for room in rooms:
        members = await members_of(db, room.id)
        for member in members:
            member.left_at = engine.now_utc()
        room.status = "expired"
        released.append((room.id, [m.user_id for m in members]))
    await db.commit()
    return released
