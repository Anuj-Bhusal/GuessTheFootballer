"""Daily Contexto endpoints. All require a signed-in user."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.db.redis import get_redis
from app.db.session import get_db
from app.models import User
from app.schemas.common import ERROR_RESPONSES
from app.schemas.daily import (
    DailyGuessIn,
    DailyHistoryItemOut,
    DailyOverviewOut,
    DailyStateOut,
    Difficulty,
    GuessResultOut,
    PlayerSuggestionOut,
)
from app.security.deps import get_current_user
from app.services.daily import service
from app.services.football.search import search_players

router = APIRouter(prefix="/daily", tags=["daily"], responses=ERROR_RESPONSES)


@router.get("", response_model=DailyOverviewOut, summary="Today's challenges and your progress")
async def daily_overview(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await service.overview(db, user)


@router.get("/search", response_model=list[PlayerSuggestionOut],
            dependencies=[Depends(rate_limit("daily_search", 120, 60, by="user"))],
            summary="Autocomplete footballer names for a guess (min. 2 characters, max. 10 results)")
async def daily_search(q: str = Query(min_length=2, max_length=100), limit: int = Query(8, ge=1, le=10),
                       _: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await search_players(db, q, limit)


@router.get("/history", response_model=list[DailyHistoryItemOut])
async def daily_history(limit: int = Query(30, ge=1, le=100), before: date | None = None,
                        user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await service.history(db, user, limit=limit, before=before)


@router.get("/{difficulty}", response_model=DailyStateOut)
async def daily_state(difficulty: Difficulty, on: date | None = Query(None, alias="date"),
                      user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Your state for today's challenge (or a past one with ``?date=YYYY-MM-DD``)."""
    return await service.get_state(db, user, difficulty, on)


@router.post("/{difficulty}/guess", response_model=GuessResultOut,
             dependencies=[Depends(rate_limit("daily_guess", 60, 60, by="user"))])
async def daily_guess(difficulty: Difficulty, body: DailyGuessIn, user: User = Depends(get_current_user),
                      db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)):
    return await service.submit_guess(db, redis, user, difficulty, player_id=body.player_id, name=body.name)


@router.post("/{difficulty}/give-up", response_model=DailyStateOut,
             dependencies=[Depends(rate_limit("daily_give_up", 10, 60, by="user"))])
async def daily_give_up(difficulty: Difficulty, user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)):
    return await service.give_up(db, user, difficulty)
