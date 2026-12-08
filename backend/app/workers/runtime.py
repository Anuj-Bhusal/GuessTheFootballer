"""Tiny periodic-job runtime for the worker process.

Each job runs in its own asyncio task. A Redis lock per job ensures that, when several
worker replicas run, only one executes a given job tick at a time. Jobs can be limited to
periods of recent activity, so an idle site lets its database sleep.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from redis.asyncio import Redis

from app.core.logging import get_logger
from app.services.activity import is_active

log = get_logger("worker")

JobFn = Callable[[], Awaitable[None]]

_RELEASE_LOCK = """
if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end
"""


@dataclass
class PeriodicJob:
    name: str
    interval_seconds: float
    fn: JobFn
    lock_ttl_seconds: int = 60
    # Run only while this activity marker exists (see app.services.activity); None = always.
    when_active: str | None = None


async def with_lock(redis: Redis, name: str, ttl_seconds: int, fn: JobFn) -> bool:
    """Run ``fn`` only if this process acquires the named lock. Returns whether it ran."""
    token = uuid.uuid4().hex
    key = f"lock:{name}"
    if not await redis.set(key, token, nx=True, ex=ttl_seconds):
        return False
    try:
        await fn()
        return True
    finally:
        await redis.eval(_RELEASE_LOCK, 1, key, token)


async def _run_job(redis: Redis, job: PeriodicJob, stop: asyncio.Event) -> None:
    while not stop.is_set():
        started = time.monotonic()
        try:
            if job.when_active is None or await is_active(redis, job.when_active):
                await with_lock(redis, f"job:{job.name}", job.lock_ttl_seconds, job.fn)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("job_failed", job=job.name, error_type=type(exc).__name__)
        elapsed = time.monotonic() - started
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=max(job.interval_seconds - elapsed, 0.05))


async def run_jobs(redis: Redis, jobs: list[PeriodicJob], stop: asyncio.Event) -> None:
    log.info("worker_started", jobs=[j.name for j in jobs])
    tasks = [asyncio.create_task(_run_job(redis, job, stop), name=f"job-{job.name}") for job in jobs]
    await stop.wait()
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    log.info("worker_stopped")
