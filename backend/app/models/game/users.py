"""User accounts, profiles and authentication sessions."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import GAME_SCHEMA, Base, TimestampMixin, uuid_pk
from app.models.common import check_in

GS = GAME_SCHEMA


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        # Case-insensitive uniqueness without requiring the citext extension.
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
        Index("uq_users_username_lower", text("lower(username)"), unique=True),
        check_in("role", ["user", "admin"], nullable=False),
        # A registered account always has an e-mail address; a guest has no credentials at all.
        CheckConstraint("is_guest OR email IS NOT NULL", name="account_has_email"),
        CheckConstraint("NOT is_guest OR (email IS NULL AND password_hash IS NULL)", name="guest_has_no_credentials"),
        # Finds stale guests for the cleanup job without scanning registered accounts.
        Index("ix_users_guest_created", "created_at", postgresql_where=text("is_guest")),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # NULL only for guests (see the check constraints).
    email: Mapped[str | None] = mapped_column(String(320))
    username: Mapped[str] = mapped_column(String(32))
    # NULL for guests and for accounts that only sign in with Google.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Guests play without signing up; an account is created for them behind the scenes.
    is_guest: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    role: Mapped[str] = mapped_column(String(16), server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile: Mapped[UserProfile] = relationship(back_populates="user", lazy="joined", uselist=False)


class UserProfile(TimestampMixin, Base):
    __tablename__ = "user_profiles"
    __table_args__ = {"schema": GS}

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), primary_key=True)
    display_name: Mapped[str | None] = mapped_column(String(48))
    bio: Mapped[str | None] = mapped_column(Text)
    country_code: Mapped[str | None] = mapped_column(String(2))
    favorite_club: Mapped[str | None] = mapped_column(String(64))
    # Generated avatar (no file uploads needed): a preset id + accent colour.
    avatar_preset: Mapped[str] = mapped_column(String(32), server_default="ball")
    avatar_color: Mapped[str] = mapped_column(String(7), server_default="#22c55e")

    user: Mapped[User] = relationship(back_populates="profile")


class AuthSession(Base):
    """Server-side session. Only a SHA-256 hash of the cookie token is stored."""

    __tablename__ = "auth_sessions"
    __table_args__ = {"schema": GS}

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(255))


class EmailToken(Base):
    """Single-use tokens for e-mail verification and password reset (hash only)."""

    __tablename__ = "email_tokens"
    __table_args__ = (
        check_in("purpose", ["verify_email", "reset_password"], nullable=False),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OAuthIdentity(Base):
    """A sign-in identity at an external provider (Google), linked to one account.

    ``subject`` is the provider's stable user id (Google's ``sub``); the e-mail address can
    change at the provider, so it is stored for reference only and never used to look users up.
    """

    __tablename__ = "oauth_identities"
    __table_args__ = (
        UniqueConstraint("provider", "subject"),
        UniqueConstraint("user_id", "provider"),
        check_in("provider", ["google"], nullable=False),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(16))
    subject: Mapped[str] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(320))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
