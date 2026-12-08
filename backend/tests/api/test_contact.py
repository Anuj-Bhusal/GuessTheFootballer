"""Public contact form."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.models import ContactMessage
from app.services.email_service import test_outbox

VALID = {"name": "Sam", "email": "sam@example.com", "topic": "bug", "message": "The timer froze on my turn."}


async def _post(client: httpx.AsyncClient, body: dict) -> httpx.Response:
    csrf = (await client.get("/api/v1/auth/csrf")).json()["csrf_token"]
    return await client.post("/api/v1/contact", headers={"x-csrf-token": csrf}, json=body)


async def _count(db) -> int:
    return (await db.execute(select(func.count()).select_from(ContactMessage))).scalar_one()


async def test_anonymous_message_is_stored(client: httpx.AsyncClient, db) -> None:
    response = await _post(client, VALID)
    assert response.status_code == 202
    row = (await db.execute(select(ContactMessage))).scalar_one()
    assert (row.name, row.email, row.topic, row.status, row.user_id) == ("Sam", "sam@example.com", "bug", "new", None)


async def test_signed_in_sender_is_linked(make_user, db) -> None:
    user = await make_user("contact_user")
    assert (await user.post("/api/v1/contact", json=VALID)).status_code == 202
    row = (await db.execute(select(ContactMessage))).scalar_one()
    assert str(row.user_id) == user.id


async def test_honeypot_is_accepted_but_dropped(client: httpx.AsyncClient, db) -> None:
    response = await _post(client, {**VALID, "website": "http://spam.example"})
    assert response.status_code == 202
    assert response.json()["message"] == "Thanks! Your message has been received."
    assert await _count(db) == 0


@pytest.mark.parametrize("override", [
    {"email": "not-an-email"}, {"message": "short"}, {"name": "   "}, {"topic": "sales"}, {"message": "x" * 4001},
])
async def test_validation(client: httpx.AsyncClient, db, override: dict) -> None:
    response = await _post(client, {**VALID, **override})
    assert response.status_code == 422
    assert await _count(db) == 0


async def test_requires_csrf(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/v1/contact", json=VALID)).status_code == 403


async def test_forwarded_to_inbox_when_configured(client: httpx.AsyncClient, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "contact_inbox_email", "support@example.com")
    test_outbox.clear()
    assert (await _post(client, VALID)).status_code == 202
    assert [m.to for m in test_outbox] == ["support@example.com"]
    assert "The timer froze" in test_outbox[0].body
    assert "sam@example.com" in test_outbox[0].body


async def test_rate_limited(client: httpx.AsyncClient, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)  # disabled by default in tests
    statuses = [(await _post(client, VALID)).status_code for _ in range(6)]
    assert statuses[:5] == [202] * 5
    assert statuses[5] == 429


async def test_api_responses_are_noindex(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/auth/csrf")
    assert response.headers["x-robots-tag"] == "noindex, nofollow"
