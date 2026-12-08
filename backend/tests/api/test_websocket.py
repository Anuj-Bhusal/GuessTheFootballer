"""The realtime WebSocket: ticket authentication, origin checks, actions and per-user pushes."""

from __future__ import annotations

import asyncio
import contextlib
import uuid

import httpx
from httpx_ws import WebSocketDisconnect, WebSocketUpgradeError, aconnect_ws
from httpx_ws.transport import ASGIWebSocketTransport

from app.db.redis import get_redis_client
from app.websocket.manager import connection_manager
from tests.factories import build_world


@contextlib.asynccontextmanager
async def ws_client(app):
    """An httpx client speaking WebSocket to the app in-process, with the event relay running.

    Opened inside each test (not a yield fixture): the transport's task group must be entered
    and exited by the same task.
    """
    await connection_manager.start(get_redis_client())
    try:
        async with httpx.AsyncClient(transport=ASGIWebSocketTransport(app), base_url="http://testserver") as client:
            yield client
    finally:
        await connection_manager.stop()


async def _ticket(user) -> str:
    return (await user.post("/api/v1/auth/ws-ticket")).json()["ticket"]


async def _close_code(client: httpx.AsyncClient, url: str, headers: dict | None = None) -> int | str:
    """Connect and return the close code the server used (or "rejected" if the upgrade failed)."""
    result: int | str = "open"
    try:
        async with aconnect_ws(url, client, headers=dict(headers or {})) as ws:
            await ws.receive_json()
    except* WebSocketDisconnect as group:
        result = group.exceptions[0].code
    except* WebSocketUpgradeError:
        result = "rejected"
    return result


async def _receive_until(ws, event_type: str, seen: list | None = None, wait: float = 3.0) -> dict:
    """Wait for an event type; other events are appended to ``seen`` (if given)."""
    async with asyncio.timeout(wait):
        while True:
            message = await ws.receive_json()
            if message["type"] == event_type:
                return message
            if seen is not None:
                seen.append(message)


async def test_invalid_ticket_is_rejected(app) -> None:
    async with ws_client(app) as ws_http:
        assert await _close_code(ws_http, "/ws?ticket=not-a-real-ticket") == 4401
        assert await _close_code(ws_http, "/ws") == 4401


async def test_foreign_origin_is_rejected(app, make_user) -> None:
    user = await make_user("origin")
    ticket = await _ticket(user)
    async with ws_client(app) as ws_http:
        code = await _close_code(ws_http, f"/ws?ticket={ticket}", headers={"origin": "https://evil.example"})
    assert code in (4403, "rejected")


async def test_ticket_is_single_use_and_ping_works(app, make_user) -> None:
    user = await make_user("pinger")
    ticket = await _ticket(user)
    async with ws_client(app) as ws_http, aconnect_ws(f"/ws?ticket={ticket}", ws_http) as ws:
        hello = await ws.receive_json()
        assert hello["type"] == "connected" and hello["data"]["user_id"] == user.id
        await ws.send_json({"type": "ping", "id": "1"})
        ack = await _receive_until(ws, "ack")
        assert ack["data"] == {"id": "1", "ok": True, "result": {"pong": "ok"}}
        await ws.send_json({"type": "nope", "id": "2"})
        unknown = await _receive_until(ws, "ack")
        assert unknown["data"]["ok"] is False and unknown["data"]["error"]["code"] == "unknown_action"
    async with ws_client(app) as ws_http:
        assert await _close_code(ws_http, f"/ws?ticket={ticket}") == 4401  # tickets are single-use


async def test_pushes_are_per_user_and_secret_safe(app, make_user, db) -> None:
    world = await build_world(db)
    alice, bob = await make_user("alice_ws"), await make_user("bob_ws")
    room = (await alice.post("/api/v1/rooms", json={"max_players": 2})).json()
    ticket = await _ticket(alice)
    async with ws_client(app) as ws_http, aconnect_ws(f"/ws?ticket={ticket}", ws_http) as ws:
        await _receive_until(ws, "connected")
        initial = await _receive_until(ws, "room.state")  # resync on connect
        assert initial["data"]["id"] == room["id"]

        await bob.post("/api/v1/rooms/join", json={"code": room["code"]})
        await bob.post(f"/api/v1/rooms/{room['id']}/ready", json={"ready": True})
        session_id = (await alice.post(f"/api/v1/rooms/{room['id']}/start")).json()["active_session_id"]
        selecting = await _receive_until(ws, "game.state")
        assert selecting["data"]["me"]["user_id"] == alice.id  # Alice receives only her own projection

        # Bob picks Alice's footballer; Alice picks Bob's over the WebSocket.
        await bob.post(f"/api/v1/games/{session_id}/selection",
                       json={"player_id": str(world.players["Thierry Henry"].id)})
        await ws.send_json({"type": "game.select", "id": "sel", "data": {
            "session_id": session_id, "payload": {"player_id": str(world.players["Neymar"].id)}}})
        seen: list[dict] = []
        ack = await _receive_until(ws, "ack", seen=seen)
        assert ack["data"]["ok"] is True, ack

        def playing_state() -> dict | None:
            return next((e for e in seen if e["type"] == "game.state" and e["data"]["status"] == "playing"), None)

        with contextlib.suppress(TimeoutError):
            while playing_state() is None:
                seen.append(await _receive_until(ws, "game.state"))
        playing = playing_state()
        assert playing is not None
        text = httpx.Response(200, json=playing).text
        assert str(world.players["Thierry Henry"].id) not in text and "Thierry Henry" not in text
        assert playing["data"]["selection_task"]["footballer"]["name"] == "Neymar"

        await ws.send_json({"type": "game.sync", "id": "sync", "data": {"session_id": session_id}})
        synced = await _receive_until(ws, "ack")
        assert synced["data"]["result"]["id"] == session_id
        assert "Thierry Henry" not in httpx.Response(200, json=synced).text

        bogus = str(uuid.uuid4())
        await ws.send_json({"type": "game.sync", "id": "x", "data": {"session_id": bogus}})
        denied = await _receive_until(ws, "ack")
        assert denied["data"]["ok"] is False and denied["data"]["error"]["code"] == "game_not_found"
