"""Sign in with Google: the OIDC flow, account linking rules and guest upgrades.

Google itself is replaced by a fake token endpoint; everything else (state, cookies,
nonce, sessions, the database) runs for real.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Iterator
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AuthSession, OAuthIdentity, User
from app.services import google_oauth
from tests.conftest import _new_client

CLIENT_ID = "test-client.apps.googleusercontent.com"


@pytest.fixture(autouse=True)
def google_configured(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def _id_token(claims: dict) -> str:
    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'RS256'})}.{part(claims)}.signature"


class FakeGoogle:
    """Stands in for Google's token endpoint; ``claims`` are merged into a valid ID token."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, redis) -> None:
        self.redis = redis
        self.claims: dict = {}
        self.exchanged: list[tuple[str, str]] = []
        self._nonce: str | None = None
        monkeypatch.setattr(google_oauth, "exchange_code", self._exchange)

    async def _exchange(self, code: str, verifier: str) -> dict:
        self.exchanged.append((code, verifier))
        claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "exp": time.time() + 300,
                  "nonce": self._nonce, "sub": "google-sub-1", "email": "Fan@Gmail.com", "email_verified": True,
                  **self.claims}
        return {"id_token": _id_token(claims), "access_token": "unused"}

    async def sign_in(self, http: httpx.AsyncClient, next_path: str = "/daily") -> httpx.Response:
        start = await http.get("/api/v1/auth/google/start", params={"next": next_path})
        assert start.status_code == 302, start.text
        state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
        self._nonce = json.loads(await self.redis.get(f"oauth:google:{state}"))["nonce"]
        return await http.get("/api/v1/auth/google/callback", params={"code": "auth-code", "state": state})


@pytest.fixture
def google(monkeypatch, redis) -> FakeGoogle:
    return FakeGoogle(monkeypatch, redis)


@pytest.fixture
async def browser(app):
    async with _new_client(app) as http:
        yield http


async def _csrf(http: httpx.AsyncClient) -> str:
    return (await http.get("/api/v1/auth/csrf")).json()["csrf_token"]


async def test_providers_and_authorization_request(browser, redis) -> None:
    assert (await browser.get("/api/v1/auth/providers")).json() == {"password": True, "google": True}
    start = await browser.get("/api/v1/auth/google/start", params={"next": "/play"})
    assert start.status_code == 302
    url = urlsplit(start.headers["location"])
    params = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert f"{url.scheme}://{url.netloc}{url.path}" == google_oauth.AUTHORIZATION_URL
    assert params["client_id"] == CLIENT_ID
    assert params["redirect_uri"] == "http://testserver/api/v1/auth/google/callback"
    assert params["response_type"] == "code" and params["scope"] == "openid email"
    assert params["code_challenge_method"] == "S256" and len(params["code_challenge"]) == 43
    # The state is tied to this browser by an HttpOnly cookie scoped to the Google endpoints.
    cookie = start.headers["set-cookie"]
    assert f"gtf_oauth_state={params['state']}" in cookie and "HttpOnly" in cookie
    assert "Path=/api/v1/auth/google" in cookie
    assert await redis.ttl(f"oauth:google:{params['state']}") > 0


async def test_new_google_user_gets_an_account(browser, google, db, app) -> None:
    callback = await google.sign_in(browser, next_path="/play")
    assert callback.status_code == 303 and callback.headers["location"] == "/play"
    me = (await browser.get("/api/v1/auth/me")).json()
    assert (me["email"], me["email_verified"], me["is_guest"], me["has_password"]) == (
        "fan@gmail.com", True, False, False)
    assert me["providers"] == ["google"]
    # A footballer username, not the person's real name.
    assert me["username"].rsplit("_", 1)[1].isdigit()
    # The PKCE verifier stored at the start was used for the code exchange.
    assert google.exchanged[0][0] == "auth-code" and len(google.exchanged[0][1]) >= 43

    # Signing in again finds the same account through the Google subject id.
    async with _new_client(app) as other:
        await google.sign_in(other)
        assert (await other.get("/api/v1/auth/me")).json()["id"] == me["id"]
    assert len((await db.execute(select(OAuthIdentity))).scalars().all()) == 1


async def test_guest_is_upgraded_in_place(browser, google) -> None:
    guest = (await browser.post("/api/v1/auth/guest", headers={"x-csrf-token": await _csrf(browser)})).json()
    await google.sign_in(browser)
    me = (await browser.get("/api/v1/auth/me")).json()
    assert me["id"] == guest["id"] and me["username"] == guest["username"]
    assert me["is_guest"] is False and me["email"] == "fan@gmail.com" and me["providers"] == ["google"]


async def test_verified_account_with_same_email_is_linked(make_user, google, db, app) -> None:
    member = await make_user("member")
    await db.execute(update(User).where(User.id == member.id).values(
        email="fan@gmail.com", email_verified_at=User.created_at))
    await db.commit()
    async with _new_client(app) as http:
        await google.sign_in(http)
        assert (await http.get("/api/v1/auth/me")).json()["id"] == member.id
    # The password keeps working, and the existing session was not touched.
    assert (await member.get("/api/v1/auth/me")).status_code == 200


async def test_unverified_account_with_same_email_loses_its_unproven_password(make_user, google, db, app) -> None:
    squatter = await make_user("squatter")  # registered fan@gmail.com without ever verifying it
    await db.execute(update(User).where(User.id == squatter.id).values(email="fan@gmail.com"))
    await db.commit()
    async with _new_client(app) as http:
        await google.sign_in(http)
        me = (await http.get("/api/v1/auth/me")).json()
    assert me["id"] == squatter.id and me["email_verified"] is True and me["has_password"] is False
    # Whoever set that password is signed out and cannot sign in with it again.
    assert (await squatter.get("/api/v1/auth/me")).status_code == 401
    login = await squatter.post("/api/v1/auth/login",
                                json={"identifier": "squatter", "password": "correct-horse-battery"})
    assert login.status_code == 401


async def test_state_must_match_the_browser_and_is_single_use(browser, google, app, redis) -> None:
    start = await browser.get("/api/v1/auth/google/start")
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    # Another browser (no state cookie) cannot complete this sign-in: no login CSRF.
    async with _new_client(app) as attacker:
        response = await attacker.get("/api/v1/auth/google/callback", params={"code": "c", "state": state})
        assert response.headers["location"] == "/login?error=google_failed"
    google._nonce = json.loads(await redis.get(f"oauth:google:{state}"))["nonce"]
    ok = await browser.get("/api/v1/auth/google/callback", params={"code": "c", "state": state})
    assert ok.headers["location"] == "/dashboard"
    browser.cookies.set("gtf_oauth_state", state, path="/api/v1/auth/google")
    replay = await browser.get("/api/v1/auth/google/callback", params={"code": "c", "state": state})
    assert replay.headers["location"] == "/login?error=google_failed"


@pytest.mark.parametrize(("claims", "reason"), [
    ({"aud": "someone-else"}, "bad_audience"),
    ({"iss": "https://evil.example"}, "bad_issuer"),
    ({"exp": 1}, "expired"),
    ({"nonce": "other"}, "bad_nonce"),
    ({"email_verified": False}, "email_not_verified"),
    ({"sub": ""}, "missing_identity"),
])
def test_id_token_claims_are_validated(claims: dict, reason: str) -> None:
    base = {"iss": "accounts.google.com", "aud": CLIENT_ID, "exp": time.time() + 60, "nonce": "n",
            "sub": "1", "email": "a@b.c", "email_verified": True}
    assert google_oauth.validate_claims({**base}, nonce="n").subject == "1"
    with pytest.raises(google_oauth.OAuthError) as caught:
        google_oauth.validate_claims({**base, **claims}, nonce="n")
    assert caught.value.reason == reason


async def test_failed_or_cancelled_sign_in_creates_nothing(browser, google, db) -> None:
    google.claims = {"email_verified": False}
    failed = await google.sign_in(browser)
    assert failed.headers["location"] == "/login?error=google_failed"
    cancelled = await browser.get("/api/v1/auth/google/callback", params={"error": "access_denied"})
    assert cancelled.headers["location"] == "/login?error=google_cancelled"
    assert (await db.execute(select(User))).scalars().all() == []
    assert (await db.execute(select(AuthSession))).scalars().all() == []


@pytest.mark.parametrize("value", ["https://evil.example/x", "//evil.example", "/\\evil", "daily", "/ok\r\nx", ""])
def test_unsafe_return_paths_fall_back(value: str) -> None:
    assert google_oauth.safe_next_path(value) == "/dashboard"
    assert google_oauth.safe_next_path("/room/abc?x=1") == "/room/abc?x=1"


async def test_google_disabled(browser, monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "")
    get_settings.cache_clear()
    assert (await browser.get("/api/v1/auth/providers")).json()["google"] is False
    start = await browser.get("/api/v1/auth/google/start")
    assert start.headers["location"] == "/login?error=google_unavailable"


async def test_session_cookie_is_first_party_and_http_only(browser, google, db: AsyncSession) -> None:
    callback = await google.sign_in(browser)
    cookies = callback.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith("gtf_session="))
    assert "HttpOnly" in session and "SameSite=lax" in session and "Domain" not in session
