"""Random matchmaking on top of the shared game engine.

The live queue is a Redis sorted set (member = user id, score = enqueue time). A worker
tick claims a batch atomically with a Lua script, so two matchers can never take the same
user. ``matchmaking_queue`` rows in PostgreSQL are the durable record of each request.

A match forms as soon as ``max_players`` are waiting, or with at least ``min_players``
once the oldest ticket has waited ``partial_match_after_seconds``. The matched players get
a single-use ``matchmade`` room and the game starts immediately; from there it is exactly
the same engine as private rooms.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict
from app.core.game_config import get_game_config
from app.core.logging import get_logger
from app.models import MatchmakingTicket, Room, RoomPlayer, User
from app.schemas.multiplayer import MatchmakingStatusOut
from app.services.multiplayer import engine
from app.services.multiplayer.rooms import active_membership, new_code

log = get_logger(__name__)

QUEUE_KEY = "mm:queue"

# Atomically claim a batch: KEYS[1]=queue; ARGV = now, min, max, partial_after_seconds.
_CLAIM = """
local n = redis.call('ZCARD', KEYS[1])
local min_players = tonumber(ARGV[2])
local max_players = tonumber(ARGV[3])
if n < min_players then return {} end
local take = 0
if n >= max_players then
  take = max_players
else
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  if tonumber(ARGV[1]) - tonumber(oldest[2]) >= tonumber(ARGV[4]) then take = n else return {} end
end
local batch = redis.call('ZRANGE', KEYS[1], 0, take - 1, 'WITHSCORES')
local ids = {}
for i = 1, #batch, 2 do ids[#ids + 1] = batch[i] end
redis.call('ZREM', KEYS[1], unpack(ids))
return batch
"""


async def join_queue(db: AsyncSession, redis: Redis, user: User) -> MatchmakingStatusOut:
    if await active_membership(db, user.id) is not None:
        raise Conflict("Leave your current room before matchmaking.", code="already_in_room")
    existing = (await db.execute(select(MatchmakingTicket).where(
        MatchmakingTicket.user_id == user.id, MatchmakingTicket.status == "waiting"))).scalar_one_or_none()
    if existing is None:
        db.add(MatchmakingTicket(user_id=user.id, status="waiting"))
        try:
            await db.commit()
        except IntegrityError:  # concurrent join: the other request created the ticket
            await db.rollback()
    await redis.zadd(QUEUE_KEY, {str(user.id): time.time()}, nx=True)
    return await status(db, redis, user)


async def leave_queue(db: AsyncSession, redis: Redis, user_id: uuid.UUID) -> bool:
    await redis.zrem(QUEUE_KEY, str(user_id))
    result = await db.execute(update(MatchmakingTicket).where(
        MatchmakingTicket.user_id == user_id, MatchmakingTicket.status == "waiting")
        .values(status="cancelled", resolved_at=datetime.now(UTC)))
    await db.commit()
    return bool(result.rowcount)


async def status(db: AsyncSession, redis: Redis, user: User) -> MatchmakingStatusOut:
    ticket = (await db.execute(select(MatchmakingTicket).where(MatchmakingTicket.user_id == user.id)
                               .order_by(MatchmakingTicket.enqueued_at.desc()).limit(1))).scalar_one_or_none()
    waiting = int(await redis.zcard(QUEUE_KEY))
    if ticket is not None and ticket.status == "waiting":
        return MatchmakingStatusOut(status="waiting", waiting_since=ticket.enqueued_at, players_waiting=waiting)
    if ticket is not None and ticket.status == "matched" and ticket.session_id:
        session = await engine.active_session_for_room(db, ticket.room_id) if ticket.room_id else None
        if session is not None:
            return MatchmakingStatusOut(status="matched", room_id=ticket.room_id, session_id=session.id,
                                        players_waiting=waiting)
    return MatchmakingStatusOut(status="idle", players_waiting=waiting)


async def _valid_tickets(db: AsyncSession, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, MatchmakingTicket]:
    tickets = (await db.execute(select(MatchmakingTicket).where(
        MatchmakingTicket.user_id.in_(user_ids), MatchmakingTicket.status == "waiting")
        .with_for_update(skip_locked=True))).scalars()
    valid = {}
    for ticket in tickets:
        if await active_membership(db, ticket.user_id) is None:
            valid[ticket.user_id] = ticket
    return valid


async def create_match(db: AsyncSession, tickets: list[MatchmakingTicket]) -> tuple[Room, uuid.UUID]:
    ordered = sorted(tickets, key=lambda t: t.enqueued_at)
    room = Room(code=new_code(), invite_token=uuid.uuid4().hex, owner_id=ordered[0].user_id, kind="matchmade",
                status="open", max_players=len(ordered), expires_at=engine.now_utc())
    db.add(room)
    await db.flush()
    members = []
    for seat, ticket in enumerate(ordered):
        member = RoomPlayer(room_id=room.id, user_id=ticket.user_id, seat=seat, is_ready=True)
        db.add(member)
        members.append(member)
    await db.flush()
    session = await engine.start_game(db, room, members)
    for ticket in ordered:
        ticket.status = "matched"
        ticket.resolved_at = engine.now_utc()
        ticket.room_id = room.id
        ticket.session_id = session.id
    return room, session.id


async def run_matchmaker(db: AsyncSession, redis: Redis) -> list[tuple[uuid.UUID, uuid.UUID, list[uuid.UUID]]]:
    """Form as many matches as possible now. Returns (room id, session id, user ids) per match."""
    cfg = get_game_config().matchmaking
    matches = []
    for _ in range(50):  # bounded per tick
        batch = await redis.eval(_CLAIM, 1, QUEUE_KEY, time.time(), cfg.min_players, cfg.max_players,
                                 cfg.partial_match_after_seconds)
        if not batch:
            break
        claimed = {uuid.UUID(batch[i]): float(batch[i + 1]) for i in range(0, len(batch), 2)}
        valid = await _valid_tickets(db, list(claimed))
        if len(valid) < cfg.min_players:
            await db.rollback()
            # Put back the users who are still eligible, keeping their place in the queue.
            if valid:
                await redis.zadd(QUEUE_KEY, {str(u): claimed[u] for u in valid})
            break
        try:
            room, session_id = await create_match(db, list(valid.values()))
            await db.commit()
        except Exception:
            await db.rollback()
            await redis.zadd(QUEUE_KEY, {str(u): claimed[u] for u in valid})
            raise
        matches.append((room.id, session_id, list(valid)))
        log.info("match_created", room_id=str(room.id), players=len(valid))
    return matches


async def expire_tickets(db: AsyncSession, redis: Redis) -> list[uuid.UUID]:
    ttl = get_game_config().matchmaking.ticket_ttl_seconds
    cutoff = time.time() - ttl
    stale = [uuid.UUID(u) for u in await redis.zrangebyscore(QUEUE_KEY, "-inf", cutoff)]
    if stale:
        await redis.zrem(QUEUE_KEY, *[str(u) for u in stale])
    rows = await db.execute(update(MatchmakingTicket).where(
        MatchmakingTicket.status == "waiting",
        MatchmakingTicket.enqueued_at < datetime.fromtimestamp(cutoff, UTC))
        .values(status="expired", resolved_at=datetime.now(UTC)).returning(MatchmakingTicket.user_id))
    expired = set(stale) | set(rows.scalars())
    await db.commit()
    return list(expired)
