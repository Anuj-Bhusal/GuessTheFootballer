"""Profile management and public profiles."""

from __future__ import annotations

import uuid
from dataclasses import asdict

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, PermissionDenied
from app.models import Achievement, User, UserAchievement, UserProfile
from app.repositories import users as users_repo
from app.schemas.auth import ProfileUpdate, PublicUser
from app.schemas.users import AchievementOut, PublicProfileOut, StatisticsOut
from app.services.daily.challenges import today
from app.services.stats.service import get_statistics


async def update_profile(db: AsyncSession, user: User, changes: ProfileUpdate) -> User:
    data = changes.model_dump(exclude_unset=True)
    username = data.pop("username", None)
    if username and user.is_guest and username != user.username:
        # Guest names ("Zidane_48213") stay as they are; choosing a username is part of signing up.
        raise PermissionDenied("Create an account to choose your own username.", code="guest_account")
    if username and username.lower() != user.username.lower():
        existing = await users_repo.get_by_username(db, username)
        if existing is not None and existing.id != user.id:
            raise Conflict("This username is already taken.", code="username_taken")
    if username:
        user.username = username
    profile = user.profile
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)
    for key, value in data.items():
        if isinstance(value, str):
            value = value.strip() or None
        if key in ("avatar_preset", "avatar_color") and value is None:
            continue  # these always have a value
        setattr(profile, key, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise Conflict("This username is already taken.", code="username_taken") from exc
    return await users_repo.get_with_profile(db, user.id)


async def achievements(db: AsyncSession, user_id: uuid.UUID) -> list[AchievementOut]:
    rows = await db.execute(
        select(Achievement, UserAchievement.unlocked_at)
        .join(UserAchievement, (UserAchievement.achievement_id == Achievement.id)
              & (UserAchievement.user_id == user_id), isouter=True)
        .order_by(Achievement.sort_order, Achievement.code)
    )
    return [AchievementOut(code=a.code, name=a.name, description=a.description, icon=a.icon, unlocked_at=unlocked)
            for a, unlocked in rows]


async def statistics(db: AsyncSession, user_id: uuid.UUID) -> StatisticsOut:
    return StatisticsOut(**asdict(await get_statistics(db, user_id, today())))


async def public_profile(db: AsyncSession, username: str) -> PublicProfileOut:
    user = (await db.execute(select(User).where(func.lower(User.username) == username.lower(),
                                                User.is_active.is_(True)))).unique().scalar_one_or_none()
    if user is None:
        raise NotFound("No player with that username.", code="user_not_found")
    profile = user.profile
    return PublicProfileOut(
        user=PublicUser(id=user.id, username=user.username,
                        display_name=profile.display_name if profile else None,
                        avatar_preset=profile.avatar_preset if profile else "ball",
                        avatar_color=profile.avatar_color if profile else "#22c55e"),
        bio=profile.bio if profile else None,
        country_code=profile.country_code if profile else None,
        favorite_club=profile.favorite_club if profile else None,
        member_since=user.created_at,
        statistics=await statistics(db, user.id),
        achievements=[a for a in await achievements(db, user.id) if a.unlocked_at is not None],
    )
