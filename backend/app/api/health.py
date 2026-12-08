"""Operational health endpoints. They expose no gameplay or user data."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.logging import get_logger
from app.db.redis import get_redis_client
from app.db.session import get_engine

router = APIRouter(tags=["health"])
log = get_logger(__name__)


@router.get("/health", summary="Liveness probe")
async def health() -> dict[str, str]:
    """The process is up and serving requests."""
    return {"status": "ok"}


async def _check_database() -> bool:
    try:
        async with get_engine().connect() as conn:
            await asyncio.wait_for(conn.execute(text("SELECT 1")), timeout=3)
        return True
    except Exception as exc:  # noqa: BLE001 - report, never raise from a probe
        log.warning("health_database_failed", error_type=type(exc).__name__)
        return False


async def _check_redis() -> bool:
    try:
        return bool(await asyncio.wait_for(get_redis_client().ping(), timeout=3))
    except Exception as exc:  # noqa: BLE001
        log.warning("health_redis_failed", error_type=type(exc).__name__)
        return False


@router.get("/health/ready", summary="Readiness probe (database + Redis)")
async def ready() -> JSONResponse:
    database_ok, redis_ok = await asyncio.gather(_check_database(), _check_redis())
    healthy = database_ok and redis_ok
    return JSONResponse(
        {
            "status": "ok" if healthy else "degraded",
            "checks": {"database": "ok" if database_ok else "fail", "redis": "ok" if redis_ok else "fail"},
        },
        status_code=200 if healthy else 503,
    )
