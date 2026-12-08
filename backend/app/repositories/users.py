"""User data access."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models import User, UserProfile
from app.schemas.auth import PublicUser


async def get_with_profile(db: AsyncSession, user_id: uuid.UUID) -> User:
    stmt = (
        select(User).options(joinedload(User.profile)).where(User.id == user_id)
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).unique().scalar_one()


async def get_by_email(db: AsyncSession, email: str) -> User | None:
    return (await db.execute(select(User).where(func.lower(User.email) == email.lower()))).scalar_one_or_none()


async def get_by_username(db: AsyncSession, username: str) -> User | None:
    stmt = select(User).where(func.lower(User.username) == username.lower())
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_by_identifier(db: AsyncSession, identifier: str) -> User | None:
    return await (get_by_email(db, identifier) if "@" in identifier else get_by_username(db, identifier))


async def public_users(db: AsyncSession, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, PublicUser]:
    ids = list(set(user_ids))
    if not ids:
        return {}
    rows = await db.execute(
        select(User.id, User.username, UserProfile.display_name, UserProfile.avatar_preset, UserProfile.avatar_color)
        .join(UserProfile, UserProfile.user_id == User.id, isouter=True)
        .where(User.id.in_(ids))
    )
    return {
        r.id: PublicUser(id=r.id, username=r.username, display_name=r.display_name,
                         avatar_preset=r.avatar_preset or "ball", avatar_color=r.avatar_color or "#22c55e")
        for r in rows
    }
