"""Sign in with Google (OpenID Connect authorization-code flow with PKCE).

1. ``begin`` stores a single-use ``state`` (with the PKCE verifier, a nonce and where to
   return) in Redis for ten minutes. The endpoint also puts ``state`` in an HttpOnly cookie,
   which ties the flow to the browser that started it (no login CSRF).
2. Google redirects back with ``code`` and ``state``. ``complete`` consumes the state,
   exchanges the code at Google's token endpoint (server to server, authenticated with
   the client secret) and validates the ID token's claims.

The ID token is received straight from Google over TLS in exchange for our client secret,
so, as Google's OpenID Connect guide notes, its signature does not need to be checked
again; issuer, audience, expiry, nonce and ``email_verified`` are still validated.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.logging import get_logger
from app.security.tokens import generate_token

log = get_logger(__name__)

AUTHORIZATION_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - an endpoint URL, not a secret
ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
STATE_TTL_SECONDS = 600
_STATE_KEY = "oauth:google:{}"


class OAuthError(Exception):
    """The sign-in could not be completed. ``reason`` is logged; users only see a generic message."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class GoogleIdentity:
    subject: str
    email: str


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def safe_next_path(value: str | None, default: str = "/dashboard") -> str:
    """Only same-site relative paths: no scheme, no host, no protocol-relative ``//``."""
    if not value or len(value) > 512 or not value.startswith("/") or value.startswith(("//", "/\\")):
        return default
    if any(ch in value for ch in "\r\n\t"):
        return default
    return value


async def begin(redis: Redis, next_path: str) -> tuple[str, str]:
    """Start a sign-in. Returns ``(state, authorization_url)``."""
    settings = get_settings()
    state, nonce, verifier = generate_token(), generate_token(), generate_token(48)
    record = {"nonce": nonce, "verifier": verifier, "next": safe_next_path(next_path)}
    await redis.set(_STATE_KEY.format(state), json.dumps(record), ex=STATE_TTL_SECONDS)
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_callback_url,
        "response_type": "code",
        "scope": "openid email",
        "state": state,
        "nonce": nonce,
        "code_challenge": _b64url(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return state, f"{AUTHORIZATION_URL}?{urlencode(params)}"


async def exchange_code(code: str, verifier: str) -> dict[str, Any]:
    """Swap the authorization code for tokens (replaced by a fake in tests)."""
    settings = get_settings()
    assert settings.google_client_secret is not None
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(TOKEN_URL, data={
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": settings.google_callback_url,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret.get_secret_value(),
        }, headers={"Accept": "application/json"})
    if response.status_code != 200:
        # The body may echo request details; log only the status and Google's error code.
        error = response.json().get("error") if response.headers.get("content-type", "").startswith(
            "application/json") else None
        raise OAuthError(f"token_exchange_failed:{response.status_code}:{error}")
    return response.json()


def decode_id_token(id_token: str) -> dict[str, Any]:
    try:
        payload = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError) as exc:
        raise OAuthError("malformed_id_token") from exc


def validate_claims(claims: dict[str, Any], *, nonce: str, now: float | None = None) -> GoogleIdentity:
    client_id = get_settings().google_client_id
    now = time.time() if now is None else now
    audience = claims.get("aud")
    audiences = audience if isinstance(audience, list) else [audience]
    if claims.get("iss") not in ISSUERS:
        raise OAuthError("bad_issuer")
    if client_id not in audiences or (len(audiences) > 1 and claims.get("azp") != client_id):
        raise OAuthError("bad_audience")
    if not isinstance(claims.get("exp"), int | float) or claims["exp"] < now - 60:
        raise OAuthError("expired")
    if claims.get("nonce") != nonce:
        raise OAuthError("bad_nonce")
    subject, email = claims.get("sub"), claims.get("email")
    if not isinstance(subject, str) or not subject or not isinstance(email, str) or "@" not in email:
        raise OAuthError("missing_identity")
    if claims.get("email_verified") not in (True, "true"):
        # Only provider-verified addresses may be matched against existing accounts.
        raise OAuthError("email_not_verified")
    return GoogleIdentity(subject=subject, email=email.lower())


async def complete(redis: Redis, state: str, code: str) -> tuple[GoogleIdentity, str]:
    """Finish a sign-in. Returns ``(identity, next_path)``. Each state works once."""
    raw = await redis.getdel(_STATE_KEY.format(state))
    if raw is None:
        raise OAuthError("unknown_or_used_state")
    record = json.loads(raw)
    tokens = await exchange_code(code, record["verifier"])
    id_token = tokens.get("id_token")
    if not isinstance(id_token, str):
        raise OAuthError("no_id_token")
    identity = validate_claims(decode_id_token(id_token), nonce=record["nonce"])
    return identity, safe_next_path(record.get("next"))
