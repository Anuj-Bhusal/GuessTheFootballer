"""Worker process entry point: ``python -m app.workers.main``."""

from __future__ import annotations

import asyncio
import contextlib
import signal

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.redis import close_redis, init_redis
from app.db.session import dispose_engine, init_engine
from app.workers.jobs import build_jobs
from app.workers.runtime import run_jobs

log = get_logger("worker")


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.json_logs)
    init_engine()
    redis = init_redis()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):  # Windows dev shells
            loop.add_signal_handler(sig, stop.set)
    try:
        await run_jobs(redis, build_jobs(), stop)
    finally:
        await close_redis()
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
