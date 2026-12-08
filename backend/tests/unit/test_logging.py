"""Log hygiene: no client IPs or WebSocket tickets in uvicorn's connection lines."""

from __future__ import annotations

import logging

from app.core.logging import DropWebSocketAccessLines


def _record(msg: str, *args: object) -> logging.LogRecord:
    return logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, msg, args, None)


def test_websocket_access_lines_are_dropped() -> None:
    f = DropWebSocketAccessLines()
    assert not f.filter(_record('%s - "WebSocket %s" [accepted]', "172.20.0.1:4210", "/ws?ticket=secret"))
    assert not f.filter(_record('%s - "WebSocket %s" 403', "172.20.0.1:4210", "/ws?ticket=secret"))


def test_other_lines_are_kept() -> None:
    f = DropWebSocketAccessLines()
    assert f.filter(_record("Application startup complete."))
    assert f.filter(_record("connection open"))
