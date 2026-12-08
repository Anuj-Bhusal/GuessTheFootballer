"""ORM -> response-model conversions shared by several routers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OAuthIdentity, User
from app.schemas.auth import MeOut, ProfileOut


async def me_out(db: AsyncSession, user: User) -> MeOut:
    providers: list[str] = []
    if not user.is_guest:
        providers = sorted((await db.execute(
            select(OAuthIdentity.provider).where(OAuthIdentity.user_id == user.id))).scalars())
    profile = user.profile
    return MeOut(
        id=user.id,
        email=user.email,
        username=user.username,
        role=user.role,
        email_verified=user.email_verified_at is not None,
        is_guest=user.is_guest,
        has_password=user.password_hash is not None,
        providers=providers,
        created_at=user.created_at,
        profile=ProfileOut(
            display_name=profile.display_name if profile else None,
            bio=profile.bio if profile else None,
            country_code=profile.country_code if profile else None,
            favorite_club=profile.favorite_club if profile else None,
            avatar_preset=profile.avatar_preset if profile else "ball",
            avatar_color=profile.avatar_color if profile else "#22c55e",
        ),
    )
