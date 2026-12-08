"""Single-use WebSocket tickets.

Browsers cannot attach custom headers to WebSocket handshakes, and relying only on cookies
invites cross-site WebSocket hijacking. Instead the client obtains a ticket through an
authenticated, CSRF-protected REST call and presents it once when connecting.
"""

from __future__ import annotations

import uuid

from redis.asyncio import Redis

from app.core.config import get_settings
from app.security.tokens import generate_token, hash_token


async def issue_ws_ticket(redis: Redis, user_id: uuid.UUID) -> str:
    ticket = generate_token(24)
    await redis.set(f"ws:ticket:{hash_token(ticket)}", str(user_id), ex=get_settings().ws_ticket_ttl_seconds)
    return ticket


async def redeem_ws_ticket(redis: Redis, ticket: str | None) -> uuid.UUID | None:
    if not ticket or len(ticket) > 128:
        return None
    value = await redis.getdel(f"ws:ticket:{hash_token(ticket)}")
    return uuid.UUID(value) if value else None
