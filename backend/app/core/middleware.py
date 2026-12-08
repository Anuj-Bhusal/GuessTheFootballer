"""HTTP middleware: request ids, access logging, security headers, proxy guard.

Implemented as pure ASGI middleware so it adds no overhead to WebSocket connections
and does not buffer streaming responses.
"""

from __future__ import annotations

import hmac
import ipaddress
import re
import time
import uuid

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger, request_id_var

log = get_logger("http")
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

_SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (b"cache-control", b"no-store"),
    # API responses are application data, never search-engine content.
    (b"x-robots-tag", b"noindex, nofollow"),
]


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        incoming = dict(scope.get("headers") or []).get(b"x-request-id", b"").decode("latin-1")
        request_id = incoming if _VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        status_holder = {"status": 0}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode()))
                existing = {k.lower() for k, _ in headers}
                headers.extend(h for h in _SECURITY_HEADERS if h[0] not in existing)
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if scope["type"] == "http":
                path = scope.get("path", "")
                if not path.startswith("/health"):
                    log.info(
                        "request",
                        method=scope.get("method"),
                        path=path,
                        status=status_holder["status"],
                        duration_ms=round((time.perf_counter() - start) * 1000, 1),
                    )
            request_id_var.reset(token)


PROXY_SECRET_HEADER = b"x-gtf-proxy-secret"
CLIENT_IP_HEADER = b"x-gtf-client-ip"


class ProxyGuardMiddleware:
    """Require ``/api`` requests to come through the web front end's proxy.

    Used when the website and the API are on different hosts (free hosting: the site on
    Vercel proxies ``/api`` to the API on Render, so the session cookie stays first-party).
    The proxy adds a shared secret, so the API cannot be called around it, and the
    visitor's IP address as its own edge saw it. Without this, a caller could reach the API
    host directly with a forged ``X-Forwarded-For`` and dodge the per-IP rate limits.
    Health checks and the WebSocket (authenticated with single-use tickets) stay direct.
    """

    def __init__(self, app: ASGIApp, secret: str) -> None:
        self.app = app
        self.secret = secret.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        if not hmac.compare_digest(headers.get(PROXY_SECRET_HEADER, b""), self.secret):
            # Indistinguishable from a missing route: nothing to learn by probing the API host.
            response = JSONResponse({"error": {"code": "not_found", "message": "Not found."}}, status_code=404)
            await response(scope, receive, send)
            return
        client_ip = _valid_ip(headers.get(CLIENT_IP_HEADER, b"").decode("latin-1"))
        if client_ip:
            scope = {**scope, "client": (client_ip, 0)}
        await self.app(scope, receive, send)


def _valid_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None
