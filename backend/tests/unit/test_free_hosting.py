"""Pieces that make free hosting work: connection strings, e-mail APIs, the proxy guard, guest names."""

from __future__ import annotations

import re

import httpx
import pytest
from fastapi import FastAPI, Request

from app.core.config import normalize_database_url
from app.core.middleware import ProxyGuardMiddleware
from app.services.email_service import api_request
from app.services.guest_names import FOOTBALLERS, random_guest_name, username_stem


@pytest.mark.parametrize(("given", "expected"), [
    ("postgres://u:p@ep-cool-1.eu-central-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
     "postgresql+asyncpg://u:p@ep-cool-1.eu-central-1.aws.neon.tech/neondb?ssl=require"),
    ("postgresql://u:p@dpg-x-a/gtf", "postgresql+asyncpg://u:p@dpg-x-a/gtf"),
    ("postgresql+asyncpg://gtf:pw@postgres:5432/gtf", "postgresql+asyncpg://gtf:pw@postgres:5432/gtf"),
])
def test_provider_connection_strings_become_asyncpg_urls(given: str, expected: str) -> None:
    assert normalize_database_url(given) == expected


def test_email_api_requests() -> None:
    url, headers, body = api_request("brevo", "key-1", "Guess the Footballer <hi@example.com>", "to@example.com",
                                     "Subject", "Body")
    assert url == "https://api.brevo.com/v3/smtp/email" and headers["api-key"] == "key-1"
    assert body["sender"] == {"name": "Guess the Footballer", "email": "hi@example.com"}
    assert body["to"] == [{"email": "to@example.com"}] and body["textContent"] == "Body"

    url, headers, body = api_request("resend", "key-2", "GTF <hi@example.com>", "to@example.com", "S", "B")
    assert url == "https://api.resend.com/emails" and headers["Authorization"] == "Bearer key-2"
    assert body == {"from": "GTF <hi@example.com>", "to": ["to@example.com"], "subject": "S", "text": "B"}


def _guarded_app() -> FastAPI:
    app = FastAPI()

    @app.get("/api/v1/ip")
    async def ip(request: Request) -> dict:
        return {"ip": request.client.host if request.client else None}

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    app.add_middleware(ProxyGuardMiddleware, secret="s3cret")
    return app


async def test_proxy_guard() -> None:
    transport = httpx.ASGITransport(app=_guarded_app(), client=("10.0.0.1", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://api") as http:
        # Straight to the API host: refused, even with a forged forwarding header.
        direct = await http.get("/api/v1/ip", headers={"x-forwarded-for": "1.2.3.4"})
        assert direct.status_code == 404
        assert (await http.get("/api/v1/ip", headers={"x-gtf-proxy-secret": "wrong"})).status_code == 404
        # Health checks stay reachable for the host's probes.
        assert (await http.get("/health")).status_code == 200
        # Through the proxy: the visitor IP it reports is used for rate limiting.
        proxied = await http.get("/api/v1/ip", headers={"x-gtf-proxy-secret": "s3cret",
                                                        "x-gtf-client-ip": "203.0.113.9"})
        assert proxied.json() == {"ip": "203.0.113.9"}
        garbage = await http.get("/api/v1/ip", headers={"x-gtf-proxy-secret": "s3cret", "x-gtf-client-ip": "x"})
        assert garbage.json() == {"ip": "10.0.0.1"}


def test_guest_names() -> None:
    assert username_stem("Di Stéfano") == "DiStefano"
    assert username_stem("Eto'o") == "Etoo"
    pattern = re.compile(r"^[A-Za-z0-9_]{3,20}$")  # the normal username rules
    for name in FOOTBALLERS:
        assert pattern.match(f"{username_stem(name)}_12345"), name
    username, display = random_guest_name()
    stem, number = username.rsplit("_", 1)
    assert len(number) == 5 and display.endswith(f" #{number}")
    assert any(username_stem(name) == stem for name in FOOTBALLERS)
