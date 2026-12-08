"""Registration, login, sessions, e-mail verification and password reset."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotAuthenticated, PermissionDenied, ServiceUnavailable, ValidationFailed
from app.core.logging import get_logger
from app.models import AuthSession, EmailToken, OAuthIdentity, User, UserProfile, UserStatistics
from app.repositories import users as users_repo
from app.schemas.auth import AVATAR_PRESETS
from app.security.passwords import hash_password, needs_rehash, verify_password
from app.security.tokens import generate_token, hash_token
from app.services import email_service
from app.services.guest_names import random_guest_name
from app.services.stats.service import rebuild_daily_streak

log = get_logger(__name__)


@dataclass
class IssuedSession:
    token: str
    expires_at: datetime


def _now() -> datetime:
    return datetime.now(UTC)


async def register(db: AsyncSession, *, email: str, username: str, password: str,
                   guest: User | None = None) -> User:
    """Create an account, or turn the caller's guest account into a full one (keeping its games)."""
    email = email.strip().lower()
    upgrading = guest is not None and guest.is_guest
    if await users_repo.get_by_email(db, email):
        # Registration necessarily reveals that an e-mail is taken; the endpoint is rate limited.
        raise Conflict("An account with this e-mail already exists.", code="email_taken")
    taken = await users_repo.get_by_username(db, username)
    if taken is not None and not (upgrading and guest is not None and taken.id == guest.id):
        raise Conflict("This username is already taken.", code="username_taken")

    if upgrading and guest is not None:
        user = guest
        user.email, user.username, user.is_guest = email, username, False
        user.password_hash = await hash_password(password)
        if user.profile is not None:
            user.profile.display_name = username
    else:
        user = User(email=email, username=username, password_hash=await hash_password(password))
        db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:  # concurrent registration with the same e-mail/username
        await db.rollback()
        raise Conflict("This e-mail or username is already taken.", code="account_exists") from exc
    if upgrading:
        # Wins played as a guest count towards the streak that is saved from now on.
        await rebuild_daily_streak(db, user.id)
    else:
        db.add(UserProfile(user_id=user.id, display_name=username))
        db.add(UserStatistics(user_id=user.id))
    token = await _issue_email_token(db, user, "verify_email",
                                     timedelta(hours=get_settings().email_verification_ttl_hours))
    await db.commit()
    user = await users_repo.get_with_profile(db, user.id)
    assert user.email is not None
    await email_service.send_verification_email(user.email, token)
    log.info("user_registered", user_id=str(user.id), from_guest=upgrading)
    return user


# ---------------------------------------------------------------- guests
# Accent colours for guest avatars (all readable on the dark theme).
GUEST_COLORS = ("#22c55e", "#38bdf8", "#f59e0b", "#f472b6", "#a78bfa", "#fb7185", "#2dd4bf", "#facc15")


async def _new_account(db: AsyncSession, *, is_guest: bool, email: str | None = None) -> User:
    """Insert an account with a generated footballer name ("Zidane_48213" / "Zidane #48213")."""
    for _ in range(8):
        username, display_name = random_guest_name()
        if await users_repo.get_by_username(db, username):
            continue
        user = User(username=username, is_guest=is_guest, email=email,
                    email_verified_at=_now() if email else None)
        db.add(user)
        try:
            async with db.begin_nested():
                await db.flush()
        except IntegrityError:
            continue  # lost a race for the same name: pick another
        db.add(UserProfile(user_id=user.id, display_name=display_name, avatar_preset=secrets.choice(AVATAR_PRESETS),
                           avatar_color=secrets.choice(GUEST_COLORS)))
        db.add(UserStatistics(user_id=user.id))
        return user
    raise ServiceUnavailable("Could not create an account right now. Please try again.", code="name_unavailable")


async def create_guest(db: AsyncSession) -> User:
    user = await _new_account(db, is_guest=True)
    await db.commit()
    log.info("guest_created", user_id=str(user.id))
    return await users_repo.get_with_profile(db, user.id)


async def delete_stale_guests(db: AsyncSession, *, min_age: timedelta = timedelta(days=1), limit: int = 500) -> int:
    """Delete guests older than ``min_age`` that nobody can sign in as any more (no live
    session), or that never played: a bounced visit or a crawler leaves nothing worth keeping
    for the session's whole lifetime. If such a visitor comes back they simply get a new guest.

    Guests that took part in a multiplayer game, own a room or sit in one are kept: deleting
    them would cascade into other players' games.
    """
    result = await db.execute(text(
        """
        DELETE FROM game.users WHERE id IN (
            SELECT u.id FROM game.users u
            WHERE u.is_guest AND u.created_at < :cutoff
              AND (NOT EXISTS (SELECT 1 FROM game.auth_sessions s
                               WHERE s.user_id = u.id AND s.revoked_at IS NULL AND s.expires_at > now())
                   OR NOT EXISTS (SELECT 1 FROM game.daily_attempts a WHERE a.user_id = u.id))
              AND NOT EXISTS (SELECT 1 FROM game.game_participants p WHERE p.user_id = u.id)
              AND NOT EXISTS (SELECT 1 FROM game.rooms r WHERE r.owner_id = u.id)
              AND NOT EXISTS (SELECT 1 FROM game.room_players rp WHERE rp.user_id = u.id AND rp.left_at IS NULL)
            LIMIT :limit)
        """), {"cutoff": _now() - min_age, "limit": limit})
    await db.commit()
    return result.rowcount or 0


# ---------------------------------------------------------------- Google sign-in
@dataclass
class ExternalProfile:
    """A verified identity from an OpenID Connect provider."""

    provider: str
    subject: str
    email: str


async def sign_in_with_provider(db: AsyncSession, profile: ExternalProfile,
                                current: User | None) -> tuple[User, str]:
    """Find, link or create the account for an external identity. Returns ``(user, outcome)``.

    Order: an already linked identity; else an account with the same (provider-verified)
    e-mail; else the caller's guest account is upgraded in place; else a new account.
    """
    email = profile.email.strip().lower()
    identity = (await db.execute(select(OAuthIdentity).where(
        OAuthIdentity.provider == profile.provider, OAuthIdentity.subject == profile.subject))).scalar_one_or_none()
    if identity is not None:
        user = await users_repo.get_with_profile(db, identity.user_id)
        outcome = "signed_in"
    else:
        user = await users_repo.get_by_email(db, email)
        if user is not None:
            if user.email_verified_at is None:
                # Someone registered this address without proving they own it; the provider just
                # proved that this person does. Drop the unproven password and its sessions so an
                # account pre-registered by somebody else cannot be used to take this one over.
                user.password_hash = None
                user.email_verified_at = _now()
                await revoke_all_sessions(db, user.id)
                log.warning("unverified_account_claimed_by_provider", user_id=str(user.id),
                            provider=profile.provider)
            outcome = "linked"
        elif current is not None and current.is_guest:
            user = current
            user.is_guest, user.email, user.email_verified_at = False, email, _now()
            await db.flush()
            await rebuild_daily_streak(db, user.id)
            outcome = "upgraded"
        else:
            user = await _new_account(db, is_guest=False, email=email)
            outcome = "created"
        identity = OAuthIdentity(user_id=user.id, provider=profile.provider, subject=profile.subject)
        db.add(identity)
    if not user.is_active:
        raise PermissionDenied("This account is disabled.", code="account_disabled")
    identity.email = email
    identity.last_login_at = user.last_login_at = _now()
    try:
        await db.commit()
    except IntegrityError as exc:  # the same identity was linked concurrently
        await db.rollback()
        raise Conflict("Please try signing in again.", code="account_exists") from exc
    log.info("provider_sign_in", user_id=str(user.id), provider=profile.provider, outcome=outcome)
    return await users_repo.get_with_profile(db, user.id), outcome


async def authenticate(db: AsyncSession, *, identifier: str, password: str) -> User:
    user = await users_repo.get_by_identifier(db, identifier.strip())
    valid = await verify_password(user.password_hash if user else None, password)
    if user is not None and user.is_guest:  # guests have no password; never a valid login
        valid = False
    if not user or not valid or not user.is_active:
        raise NotAuthenticated("Invalid credentials.", code="invalid_credentials")
    if needs_rehash(user.password_hash):
        user.password_hash = await hash_password(password)
    user.last_login_at = _now()
    return user


async def create_session(db: AsyncSession, user: User, user_agent: str | None) -> IssuedSession:
    settings = get_settings()
    token = generate_token()
    ttl_days = settings.guest_session_ttl_days if user.is_guest else settings.session_ttl_days
    expires_at = _now() + timedelta(days=ttl_days)
    db.add(AuthSession(user_id=user.id, token_hash=hash_token(token), expires_at=expires_at,
                       user_agent=(user_agent or "")[:255] or None))
    await db.commit()
    return IssuedSession(token=token, expires_at=expires_at)


async def revoke_session(db: AsyncSession, token: str | None) -> None:
    if not token:
        return
    await db.execute(
        update(AuthSession)
        .where(AuthSession.token_hash == hash_token(token), AuthSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    await db.commit()


async def rotate_session(db: AsyncSession, user: User, token: str, user_agent: str | None) -> IssuedSession:
    """Replace the current session token with a fresh one (sliding expiry)."""
    await revoke_session(db, token)
    return await create_session(db, user, user_agent)


async def revoke_all_sessions(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


async def _issue_email_token(db: AsyncSession, user: User, purpose: str, ttl: timedelta) -> str:
    # Invalidate earlier unused tokens for the same purpose.
    await db.execute(
        update(EmailToken)
        .where(EmailToken.user_id == user.id, EmailToken.purpose == purpose, EmailToken.used_at.is_(None))
        .values(used_at=_now())
    )
    token = generate_token()
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=hash_token(token), expires_at=_now() + ttl))
    return token


async def _consume_email_token(db: AsyncSession, token: str, purpose: str) -> EmailToken:
    row = (
        await db.execute(
            select(EmailToken)
            .where(EmailToken.token_hash == hash_token(token), EmailToken.purpose == purpose)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None or row.used_at is not None or row.expires_at <= _now():
        raise ValidationFailed("This link is invalid or has expired.", code="invalid_token")
    row.used_at = _now()
    return row


async def request_password_reset(db: AsyncSession, email: str) -> None:
    """Always succeeds from the caller's perspective, so it cannot be used to probe for accounts."""
    user = await users_repo.get_by_email(db, email)
    if user is None or not user.is_active:
        return
    token = await _issue_email_token(db, user, "reset_password",
                                     timedelta(minutes=get_settings().password_reset_ttl_minutes))
    await db.commit()
    await email_service.send_password_reset_email(user.email, token)


async def reset_password(db: AsyncSession, token: str, new_password: str) -> None:
    row = await _consume_email_token(db, token, "reset_password")
    user = await db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise ValidationFailed("This link is invalid or has expired.", code="invalid_token")
    user.password_hash = await hash_password(new_password)
    await revoke_all_sessions(db, user.id)
    await db.commit()
    log.info("password_reset", user_id=str(user.id))


async def verify_email(db: AsyncSession, token: str) -> None:
    row = await _consume_email_token(db, token, "verify_email")
    user = await db.get(User, row.user_id)
    if user is None:
        raise ValidationFailed("This link is invalid or has expired.", code="invalid_token")
    user.email_verified_at = user.email_verified_at or _now()
    await db.commit()


async def resend_verification(db: AsyncSession, user: User) -> None:
    if user.email is None:
        raise AppError("Guest accounts have no e-mail address.", code="guest_account")
    if user.email_verified_at is not None:
        raise AppError("Your e-mail address is already verified.", code="already_verified")
    token = await _issue_email_token(db, user, "verify_email",
                                     timedelta(hours=get_settings().email_verification_ttl_hours))
    await db.commit()
    await email_service.send_verification_email(user.email, token)


async def change_password(db: AsyncSession, user: User, current_password: str, new_password: str) -> None:
    if user.password_hash is None:
        # Guests and Google-only accounts: a password is set through the e-mailed reset link,
        # which proves control of the address (a stolen session alone must not be enough).
        raise AppError("This account has no password yet. Use \"Forgot password\" to set one.", code="no_password")
    if not await verify_password(user.password_hash, current_password):
        raise ValidationFailed("Your current password is incorrect.", code="invalid_password")
    user.password_hash = await hash_password(new_password)
    await revoke_all_sessions(db, user.id)
    await db.commit()
