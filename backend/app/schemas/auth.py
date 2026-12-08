"""Authentication and account schemas."""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from app.schemas.common import APIModel

USERNAME_PATTERN = r"^[A-Za-z0-9_]{3,20}$"
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
AVATAR_PRESETS = ("ball", "boot", "whistle", "glove", "shirt", "trophy", "star", "flag")


def _check_password(value: str) -> str:
    if len(value) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if value.isdigit():
        raise ValueError("Password must not consist only of digits.")
    if len(set(value)) < 4:
        raise ValueError("Password is too repetitive.")
    return value


class RegisterRequest(APIModel):
    email: EmailStr = Field(max_length=320)
    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=10, max_length=128)

    _pw = field_validator("password")(_check_password)


class LoginRequest(APIModel):
    identifier: str = Field(min_length=3, max_length=320, description="E-mail address or username")
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(APIModel):
    email: EmailStr


class ResetPasswordRequest(APIModel):
    token: str = Field(min_length=20, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

    _pw = field_validator("new_password")(_check_password)


class VerifyEmailRequest(APIModel):
    token: str = Field(min_length=20, max_length=128)


class ChangePasswordRequest(APIModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

    _pw = field_validator("new_password")(_check_password)


class ProfileOut(APIModel):
    display_name: str | None
    bio: str | None
    country_code: str | None
    favorite_club: str | None
    avatar_preset: str
    avatar_color: str


class MeOut(APIModel):
    id: uuid.UUID
    # None for guests.
    email: str | None
    username: str
    role: str
    email_verified: bool
    # Guests play without signing up; daily streaks and leaderboard places need an account.
    is_guest: bool
    # False for guests and for accounts that only sign in with Google.
    has_password: bool
    # External sign-in providers linked to the account, e.g. ["google"].
    providers: list[str]
    created_at: datetime
    profile: ProfileOut


class PublicUser(APIModel):
    """What other players may see about a user."""

    id: uuid.UUID
    username: str
    display_name: str | None = None
    avatar_preset: str = "ball"
    avatar_color: str = "#22c55e"


class ProfileUpdate(APIModel):
    username: str | None = Field(default=None, pattern=USERNAME_PATTERN)
    display_name: str | None = Field(default=None, max_length=48)
    bio: str | None = Field(default=None, max_length=280)
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    favorite_club: str | None = Field(default=None, max_length=64)
    avatar_preset: str | None = None
    avatar_color: str | None = None

    @field_validator("avatar_preset")
    @classmethod
    def _preset(cls, value: str | None) -> str | None:
        if value is not None and value not in AVATAR_PRESETS:
            raise ValueError(f"avatar_preset must be one of: {', '.join(AVATAR_PRESETS)}")
        return value

    @field_validator("avatar_color")
    @classmethod
    def _color(cls, value: str | None) -> str | None:
        if value is not None and not HEX_COLOR.match(value):
            raise ValueError("avatar_color must be a hex colour like #22c55e")
        return value


class WsTicketOut(APIModel):
    ticket: str
    expires_in: int


class CsrfOut(APIModel):
    csrf_token: str


class SessionOut(APIModel):
    """Who is signed in, if anyone. Always returned with 200 so anonymous page views stay quiet."""

    authenticated: bool
    user: MeOut | None = None


class AuthProvidersOut(APIModel):
    """Which sign-in methods this deployment offers (so the UI only shows working buttons)."""

    password: bool = True
    google: bool
