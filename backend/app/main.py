"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import ProxyGuardMiddleware, RequestContextMiddleware
from app.db.redis import close_redis, init_redis
from app.db.session import dispose_engine, init_engine
from app.websocket import game_handlers  # noqa: F401 - registers WebSocket game actions
from app.websocket.manager import connection_manager
from app.websocket.router import router as websocket_router
from app.workers.jobs import build_jobs
from app.workers.runtime import run_jobs


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    init_engine()
    redis = init_redis()
    await connection_manager.start(redis)
    # Hosts without a separate worker service (Render's free plan) run the jobs in here.
    # Several API processes are fine: each job tick takes a Redis lock.
    worker_stop = asyncio.Event()
    worker = None
    if settings.run_worker_in_api:
        worker = asyncio.create_task(run_jobs(redis, build_jobs(), worker_stop), name="in-process-worker")
    get_logger(__name__).info("startup", environment=settings.environment, in_process_worker=worker is not None)
    try:
        yield
    finally:
        if worker is not None:
            worker_stop.set()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(worker, timeout=10)
        await connection_manager.stop()
        await close_redis()
        await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.json_logs)

    app = FastAPI(
        title=f"{settings.app_name} API",
        version="1.0.0",
        description=(
            "Backend for Guess the Footballer. The football knowledge base is private: "
            "there are intentionally no endpoints for browsing footballers."
        ),
        lifespan=lifespan,
        # Interactive docs are disabled in production to reduce attack surface.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    if settings.api_proxy_secret is not None:
        app.add_middleware(ProxyGuardMiddleware, secret=settings.api_proxy_secret.get_secret_value())
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", settings.csrf_header_name, "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(websocket_router)
    return app


app = create_app()
