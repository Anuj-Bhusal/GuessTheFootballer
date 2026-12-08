"""Registry of the worker's periodic jobs."""

from __future__ import annotations

from app.services.activity import MULTIPLAYER, SITE
from app.workers.runtime import PeriodicJob


def build_jobs() -> list[PeriodicJob]:
    from app.workers import game_jobs, maintenance

    # Every job waits for recent activity: when nobody uses the site, nothing queries the database.
    return [
        PeriodicJob("session_cleanup", 3600, maintenance.cleanup_expired_auth, lock_ttl_seconds=300, when_active=SITE),
        PeriodicJob("guest_cleanup", 3600, maintenance.cleanup_stale_guests, lock_ttl_seconds=300, when_active=SITE),
        PeriodicJob("daily_pregenerate", 600, maintenance.pregenerate_daily, lock_ttl_seconds=300, when_active=SITE),
        PeriodicJob("leaderboards", 300, maintenance.refresh_leaderboards, lock_ttl_seconds=240, when_active=SITE),
        PeriodicJob("game_ticker", 1, game_jobs.game_ticker, lock_ttl_seconds=30, when_active=MULTIPLAYER),
        PeriodicJob("matchmaker", 1, game_jobs.matchmaker, lock_ttl_seconds=30, when_active=MULTIPLAYER),
        PeriodicJob("room_expiry", 60, game_jobs.expire_rooms, lock_ttl_seconds=60, when_active=MULTIPLAYER),
    ]
