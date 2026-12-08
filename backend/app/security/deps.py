"""Authentication and CSRF dependencies."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import NotAuthenticated, PermissionDenied
from app.db.session import get_db
from app.models import AuthSession, User
from app.security.tokens import constant_time_equals, hash_token

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


async def resolve_session_user(db: AsyncSession, token: str | None) -> User | None:
    if not token or len(token) > 128:
        return None
    now = datetime.now(UTC)
    stmt = (
        select(User)
        .join(AuthSession, AuthSession.user_id == User.id)
        .where(
            AuthSession.token_hash == hash_token(token),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
            User.is_active.is_(True),
        )
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def csrf_protect(request: Request) -> None:
    """Double-submit CSRF check for every state-changing request.

    The frontend reads the non-HttpOnly CSRF cookie and echoes it in the X-CSRF-Token header.
    A cross-site attacker can make the browser send cookies but cannot read them to forge the header.
    """
    if request.method in SAFE_METHODS:
        return
    settings = get_settings()
    cookie = request.cookies.get(settings.csrf_cookie_name)
    header = request.headers.get(settings.csrf_header_name)
    if not constant_time_equals(cookie, header):
        raise PermissionDenied("Missing or invalid CSRF token.", code="csrf_failed")


async def get_current_user_optional(request: Request, db: AsyncSession = Depends(get_db)) -> User | None:
    token = request.cookies.get(get_settings().session_cookie_name)
    user = await resolve_session_user(db, token)
    request.state.user = user
    return user


async def get_current_user(user: User | None = Depends(get_current_user_optional)) -> User:
    if user is None:
        raise NotAuthenticated()
    return user


async def get_verified_user(user: User = Depends(get_current_user)) -> User:
    """Use for gameplay endpoints when REQUIRE_EMAIL_VERIFICATION is enabled."""
    if get_settings().require_email_verification and user.email_verified_at is None:
        raise PermissionDenied("Please verify your e-mail address first.", code="email_not_verified")
    return user
