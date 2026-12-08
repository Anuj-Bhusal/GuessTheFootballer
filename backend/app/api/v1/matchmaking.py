"""Random matchmaking queue."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.db.redis import get_redis
from app.db.session import get_db
from app.models import User
from app.schemas.common import ERROR_RESPONSES
from app.schemas.multiplayer import MatchmakingStatusOut
from app.security.deps import get_current_user
from app.services.activity import mark_multiplayer_activity
from app.services.multiplayer import matchmaking

router = APIRouter(prefix="/matchmaking", tags=["matchmaking"], responses=ERROR_RESPONSES,
                   dependencies=[Depends(mark_multiplayer_activity)])


@router.post("/join", response_model=MatchmakingStatusOut,
             dependencies=[Depends(rate_limit("mm_join", 20, 60, by="user"))])
async def join(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
               redis: Redis = Depends(get_redis)) -> MatchmakingStatusOut:
    """Enter the queue. You are matched with 1-4 other players; the game starts automatically."""
    return await matchmaking.join_queue(db, redis, user)


@router.post("/cancel", response_model=MatchmakingStatusOut)
async def cancel(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                 redis: Redis = Depends(get_redis)) -> MatchmakingStatusOut:
    await matchmaking.leave_queue(db, redis, user.id)
    return await matchmaking.status(db, redis, user)


@router.get("/status", response_model=MatchmakingStatusOut)
async def queue_status(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                       redis: Redis = Depends(get_redis)) -> MatchmakingStatusOut:
    return await matchmaking.status(db, redis, user)
