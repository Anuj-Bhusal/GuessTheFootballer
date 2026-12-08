"""Authentication, sessions and CSRF protection."""

from __future__ import annotations

import httpx

from app.services.email_service import test_outbox
from tests.conftest import register


async def _csrf(client: httpx.AsyncClient) -> str:
    return (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]


async def test_register_sets_httponly_session_cookie(client: httpx.AsyncClient) -> None:
    csrf = await _csrf(client)
    response = await client.post("/api/v1/auth/register", headers={"x-csrf-token": csrf}, json={
        "email": "Alice@Example.com", "username": "alice", "password": "a-very-good-password"})
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "alice@example.com"
    # Neither the password nor its hash ever leaves the server ("has_password" is just a flag).
    assert "a-very-good-password" not in response.text and "password_hash" not in response.text
    assert "$argon2" not in response.text
    session_cookie = next(h for h in response.headers.get_list("set-cookie") if h.startswith("gtf_session="))
    assert "httponly" in session_cookie.lower()
    assert "samesite=lax" in session_cookie.lower()
    assert any(m.to == "alice@example.com" for m in test_outbox)  # verification e-mail


async def test_unsafe_requests_require_csrf(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/auth/register", json={
        "email": "bob@example.com", "username": "bob", "password": "a-very-good-password"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
    await _csrf(client)
    response = await client.post("/api/v1/auth/register", headers={"x-csrf-token": "forged"}, json={
        "email": "bob@example.com", "username": "bob", "password": "a-very-good-password"})
    assert response.status_code == 403


async def test_login_logout_and_me(client: httpx.AsyncClient) -> None:
    await register(client, "carol")
    assert (await client.get("/api/v1/auth/me")).status_code == 200
    csrf = client.cookies.get("gtf_csrf")
    assert (await client.post("/api/v1/auth/logout", headers={"x-csrf-token": csrf})).status_code == 200
    assert (await client.get("/api/v1/auth/me")).status_code == 401

    csrf = await _csrf(client)
    bad = await client.post("/api/v1/auth/login", headers={"x-csrf-token": csrf},
                            json={"identifier": "carol", "password": "wrong-password-123"})
    assert bad.status_code == 401
    unknown = await client.post("/api/v1/auth/login", headers={"x-csrf-token": csrf},
                                json={"identifier": "nobody", "password": "wrong-password-123"})
    assert unknown.status_code == 401
    assert bad.json()["error"]["message"] == unknown.json()["error"]["message"]  # no account enumeration
    good = await client.post("/api/v1/auth/login", headers={"x-csrf-token": csrf},
                             json={"identifier": "CAROL@example.com", "password": "correct-horse-battery"})
    assert good.status_code == 200
    assert (await client.get("/api/v1/auth/me")).json()["username"] == "carol"


async def test_session_endpoint_never_401s(client: httpx.AsyncClient) -> None:
    anonymous = await client.get("/api/v1/auth/session")
    assert anonymous.status_code == 200
    assert anonymous.json() == {"authenticated": False, "user": None}

    client.cookies.set("gtf_session", "not-a-real-session-token")
    forged = await client.get("/api/v1/auth/session")
    assert forged.status_code == 200 and forged.json()["authenticated"] is False
    client.cookies.delete("gtf_session")

    await register(client, "dora")
    signed_in = (await client.get("/api/v1/auth/session")).json()
    assert signed_in["authenticated"] is True
    assert signed_in["user"]["username"] == "dora"
    assert signed_in["user"] == (await client.get("/api/v1/auth/me")).json()


async def test_weak_passwords_and_bad_usernames_rejected(client: httpx.AsyncClient) -> None:
    csrf = await _csrf(client)
    for payload in (
        {"email": "d@example.com", "username": "dave", "password": "short"},
        {"email": "d@example.com", "username": "dave", "password": "1234567890123"},
        {"email": "d@example.com", "username": "no spaces!", "password": "a-very-good-password"},
        {"email": "not-an-email", "username": "dave", "password": "a-very-good-password"},
    ):
        response = await client.post("/api/v1/auth/register", headers={"x-csrf-token": csrf}, json=payload)
        assert response.status_code == 422, payload


async def test_duplicate_username_rejected(client: httpx.AsyncClient, app) -> None:
    await register(client, "erin")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as other:
        csrf = await _csrf(other)
        response = await other.post("/api/v1/auth/register", headers={"x-csrf-token": csrf}, json={
            "email": "erin2@example.com", "username": "ERIN", "password": "a-very-good-password"})
        assert response.status_code == 409


async def test_password_change_revokes_other_sessions(make_user, app) -> None:
    user = await make_user("frank")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as second:
        csrf = await _csrf(second)
        await second.post("/api/v1/auth/login", headers={"x-csrf-token": csrf},
                           json={"identifier": "frank", "password": "correct-horse-battery"})
        assert (await second.get("/api/v1/auth/me")).status_code == 200
        response = await user.post("/api/v1/users/me/password", json={
            "current_password": "correct-horse-battery", "new_password": "an-even-better-password"})
        assert response.status_code == 200
        assert (await second.get("/api/v1/auth/me")).status_code == 401
    assert (await user.get("/api/v1/auth/me")).status_code == 200  # the changing session is renewed


async def test_password_reset_flow(client: httpx.AsyncClient) -> None:
    await register(client, "grace")
    csrf = client.cookies.get("gtf_csrf")
    test_outbox.clear()
    response = await client.post("/api/v1/auth/forgot-password", headers={"x-csrf-token": csrf},
                                 json={"email": "grace@example.com"})
    assert response.status_code == 202
    unknown = await client.post("/api/v1/auth/forgot-password", headers={"x-csrf-token": csrf},
                                json={"email": "nobody@example.com"})
    assert unknown.json() == response.json()  # same answer whether or not the account exists
    token = test_outbox[-1].body.split("token=")[1].split()[0]
    reset = await client.post("/api/v1/auth/reset-password", headers={"x-csrf-token": csrf},
                              json={"token": token, "new_password": "brand-new-password-1"})
    assert reset.status_code == 200
    again = await client.post("/api/v1/auth/reset-password", headers={"x-csrf-token": csrf},
                              json={"token": token, "new_password": "brand-new-password-2"})
    assert again.status_code in (400, 404, 422)  # tokens are single-use


async def test_ws_ticket_requires_auth(client: httpx.AsyncClient, make_user) -> None:
    csrf = await _csrf(client)
    assert (await client.post("/api/v1/auth/ws-ticket", headers={"x-csrf-token": csrf})).status_code == 401
    user = await make_user("heidi")
    response = await user.post("/api/v1/auth/ws-ticket")
    assert response.status_code == 200
    assert len(response.json()["ticket"]) >= 32


async def test_security_headers(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "x-request-id" in response.headers
