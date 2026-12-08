"""Profile, statistics, achievements and leaderboards."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.serializers import me_out
from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.models import User
from app.schemas.auth import ChangePasswordRequest, MeOut, ProfileUpdate
from app.schemas.common import ERROR_RESPONSES, Message
from app.schemas.users import (
    AchievementOut,
    Board,
    LeaderboardEntryOut,
    LeaderboardOut,
    Period,
    PublicProfileOut,
    StatisticsOut,
)
from app.security.cookies import set_session_cookies
from app.security.deps import get_current_user, get_current_user_optional
from app.services import auth_service, users_service
from app.services.stats.leaderboards import get_leaderboard

router = APIRouter(tags=["users"], responses=ERROR_RESPONSES)


@router.get("/users/me", response_model=MeOut)
async def get_me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> MeOut:
    return await me_out(db, user)


@router.patch("/users/me", response_model=MeOut, dependencies=[Depends(rate_limit("profile_update", 20, 300))])
async def update_me(body: ProfileUpdate, user: User = Depends(get_current_user),
                    db: AsyncSession = Depends(get_db)) -> MeOut:
    return await me_out(db, await users_service.update_profile(db, user, body))


@router.post("/users/me/password", response_model=Message,
             dependencies=[Depends(rate_limit("change_password", 5, 600, by="user"))])
async def change_password(body: ChangePasswordRequest, request: Request, response: Response,
                          user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Message:
    """Change the password; every other session is signed out and this one is renewed."""
    await auth_service.change_password(db, user, body.current_password, body.new_password)
    issued = await auth_service.create_session(db, user, request.headers.get("user-agent"))
    set_session_cookies(response, issued.token, issued.expires_at)
    return Message(message="Password changed. Other sessions were signed out.")


@router.get("/users/me/statistics", response_model=StatisticsOut)
async def my_statistics(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await users_service.statistics(db, user.id)


@router.get("/users/me/achievements", response_model=list[AchievementOut])
async def my_achievements(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await users_service.achievements(db, user.id)


@router.get("/users/{username}", response_model=PublicProfileOut,
            dependencies=[Depends(rate_limit("public_profile", 60, 60))])
async def public_profile(username: str, _: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await users_service.public_profile(db, username)


@router.get("/leaderboards/{board}", response_model=LeaderboardOut, tags=["leaderboards"])
async def leaderboard(board: Board, period: Period = "all_time", limit: int = Query(50, ge=1, le=100),
                      viewer: User | None = Depends(get_current_user_optional),
                      db: AsyncSession = Depends(get_db)) -> LeaderboardOut:
    entries, me = await get_leaderboard(db, board, period, limit, viewer.id if viewer else None)
    return LeaderboardOut(
        board=board, period=period,
        entries=[LeaderboardEntryOut(rank=e.rank, score=e.score, user=e.user) for e in entries],
        me=LeaderboardEntryOut(rank=me.rank, score=me.score, user=me.user) if me else None,
    )
