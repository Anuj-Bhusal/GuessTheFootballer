"""Session and CSRF cookie helpers."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import Response

from app.core.config import get_settings
from app.security.tokens import generate_token


def set_session_cookies(response: Response, token: str, expires_at: datetime) -> str:
    settings = get_settings()
    max_age = max(int((expires_at - datetime.now(UTC)).total_seconds()), 0)
    response.set_cookie(
        settings.session_cookie_name, token, max_age=max_age, expires=expires_at, httponly=True,
        secure=settings.secure_cookies, samesite="lax", path="/", domain=settings.cookie_domain,
    )
    return set_csrf_cookie(response)


def set_csrf_cookie(response: Response, token: str | None = None) -> str:
    settings = get_settings()
    token = token or generate_token(24)
    # Readable by JavaScript on purpose (double-submit pattern); carries no authority by itself.
    response.set_cookie(
        settings.csrf_cookie_name, token, max_age=settings.session_ttl_days * 86400, httponly=False,
        secure=settings.secure_cookies, samesite="lax", path="/", domain=settings.cookie_domain,
    )
    return token


def clear_session_cookies(response: Response) -> None:
    settings = get_settings()
    for name in (settings.session_cookie_name,):
        response.delete_cookie(name, path="/", domain=settings.cookie_domain, secure=settings.secure_cookies,
                               httponly=True, samesite="lax")
