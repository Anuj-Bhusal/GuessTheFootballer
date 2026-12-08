"""The realtime WebSocket endpoint: ``/ws?ticket=<single-use ticket>``.

Protocol (JSON text frames):

* client -> server: ``{"type": "<action>", "id": "<client message id>", "data": {...}}``
* server -> client acknowledgement: ``{"type": "ack", "data": {"id": ..., "ok": true, "result": ...}}``
* server -> client push events: ``{"type": "<event>", "data": {...}, "ts": <epoch ms>}``

See docs/API.md for the full event catalogue.
"""

from __future__ import annotations

import time

import orjson
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.redis import get_redis_client
from app.websocket import handlers
from app.websocket.events import encode_event
from app.websocket.manager import connection_manager
from app.websocket.tickets import redeem_ws_ticket

router = APIRouter()
log = get_logger(__name__)

MAX_MESSAGE_BYTES = 8 * 1024
# Simple per-connection flood protection: at most N messages per window.
MAX_MESSAGES_PER_WINDOW = 30
WINDOW_SECONDS = 10


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, ticket: str | None = Query(default=None)) -> None:
    settings = get_settings()
    origin = (websocket.headers.get("origin") or "").rstrip("/")
    if origin and origin not in settings.allowed_ws_origins:
        log.warning("ws_rejected_origin")
        await websocket.close(code=4403)
        return

    user_id = await redeem_ws_ticket(get_redis_client(), ticket)
    await websocket.accept()
    if user_id is None:
        # Accept-then-close lets the client see 4401 and fetch a fresh ticket.
        await websocket.close(code=4401, reason="invalid_ticket")
        return

    await connection_manager.connect(user_id, websocket)
    log.info("ws_connected", user_id=str(user_id), connections=connection_manager.connection_count)
    window_start, window_count = time.monotonic(), 0
    try:
        await websocket.send_text(orjson.dumps(encode_event("connected", {"user_id": str(user_id)})).decode())
        await handlers.on_connect(user_id)
        while True:
            raw = await websocket.receive_text()
            now = time.monotonic()
            if now - window_start > WINDOW_SECONDS:
                window_start, window_count = now, 0
            window_count += 1
            if window_count > MAX_MESSAGES_PER_WINDOW:
                await websocket.send_text(orjson.dumps(encode_event(
                    "error", {"code": "rate_limited", "message": "Too many messages."})).decode())
                continue
            if len(raw.encode()) > MAX_MESSAGE_BYTES:
                await websocket.send_text(orjson.dumps(encode_event(
                    "error", {"code": "message_too_large", "message": "Message too large."})).decode())
                continue
            await connection_manager.heartbeat(user_id)
            reply = await handlers.dispatch(user_id, raw)
            if reply is not None:
                await websocket.send_text(orjson.dumps(reply).decode())
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        log.warning("ws_error", user_id=str(user_id), error_type=type(exc).__name__)
    finally:
        last_connection = await connection_manager.disconnect(user_id, websocket)
        log.info("ws_disconnected", user_id=str(user_id), last=last_connection)
        if last_connection:
            await handlers.on_disconnect(user_id)
