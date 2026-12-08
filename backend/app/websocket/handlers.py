"""WebSocket message dispatch. Game actions are registered by app.websocket.game_handlers."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import orjson
from pydantic import ValidationError

from app.core.errors import AppError
from app.core.logging import get_logger
from app.db.redis import get_redis_client
from app.services import activity
from app.websocket.events import encode_event

log = get_logger(__name__)

Handler = Callable[[uuid.UUID, dict[str, Any]], Awaitable[Any]]
LifecycleHook = Callable[[uuid.UUID], Awaitable[None]]

_handlers: dict[str, Handler] = {}
_connect_hooks: list[LifecycleHook] = []
_disconnect_hooks: list[LifecycleHook] = []


def register(action: str) -> Callable[[Handler], Handler]:
    def decorator(fn: Handler) -> Handler:
        _handlers[action] = fn
        return fn

    return decorator


def on_connect_hook(fn: LifecycleHook) -> LifecycleHook:
    _connect_hooks.append(fn)
    return fn


def on_disconnect_hook(fn: LifecycleHook) -> LifecycleHook:
    _disconnect_hooks.append(fn)
    return fn


@register("ping")
async def _ping(_user_id: uuid.UUID, _data: dict[str, Any]) -> dict[str, str]:
    return {"pong": "ok"}


def _ack(message_id: Any, ok: bool, *, result: Any = None, error: dict[str, Any] | None = None) -> dict:
    data: dict[str, Any] = {"id": message_id, "ok": ok}
    if ok:
        data["result"] = result
    else:
        data["error"] = error
    return encode_event("ack", data)


async def dispatch(user_id: uuid.UUID, raw: str) -> dict | None:
    try:
        message = orjson.loads(raw)
    except orjson.JSONDecodeError:
        return _ack(None, False, error={"code": "invalid_json", "message": "Malformed message."})
    if not isinstance(message, dict):
        return _ack(None, False, error={"code": "invalid_message", "message": "Malformed message."})

    message_id = message.get("id")
    if message_id is not None and (not isinstance(message_id, str | int) or len(str(message_id)) > 64):
        message_id = None
    action = message.get("type")
    data = message.get("data") or {}
    handler = _handlers.get(action) if isinstance(action, str) else None
    if handler is None or not isinstance(data, dict):
        return _ack(message_id, False, error={"code": "unknown_action", "message": "Unknown action."})
    if action != "ping":
        await _mark_activity()
    try:
        result = await handler(user_id, data)
        return _ack(message_id, True, result=result)
    except AppError as exc:
        return _ack(message_id, False, error={"code": exc.code, "message": exc.message})
    except ValidationError as exc:
        details = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()]
        return _ack(message_id, False, error={"code": "validation_failed", "message": "Invalid data.",
                                              "details": details})
    except Exception as exc:
        log.exception("ws_handler_failed", action=action, error_type=type(exc).__name__)
        return _ack(message_id, False, error={"code": "internal_error", "message": "Something went wrong."})


async def _mark_activity() -> None:
    """Keep the multiplayer jobs awake while games are played over the socket (see app.services.activity)."""
    try:
        await activity.touch(get_redis_client(), activity.MULTIPLAYER, activity.MULTIPLAYER_TTL_SECONDS)
    except Exception as exc:  # noqa: BLE001 - never fail a game action over a marker
        log.warning("activity_mark_failed", error_type=type(exc).__name__)


async def on_connect(user_id: uuid.UUID) -> None:
    for hook in _connect_hooks:
        try:
            await hook(user_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("ws_connect_hook_failed", error_type=type(exc).__name__)


async def on_disconnect(user_id: uuid.UUID) -> None:
    for hook in _disconnect_hooks:
        try:
            await hook(user_id)
        except Exception as exc:  # noqa: BLE001
            log.warning("ws_disconnect_hook_failed", error_type=type(exc).__name__)
