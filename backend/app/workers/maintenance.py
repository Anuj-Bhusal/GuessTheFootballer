"""Housekeeping jobs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_

from app.core.errors import ServiceUnavailable
from app.core.logging import get_logger
from app.db.session import get_sessionmaker
from app.models import AuthSession, EmailToken
from app.services import auth_service
from app.services.daily.challenges import ensure_challenges, today
from app.services.stats.leaderboards import refresh_leaderboards as rebuild_leaderboards

log = get_logger("worker.maintenance")


async def cleanup_expired_auth() -> None:
    """Delete long-expired sessions and e-mail tokens."""
    cutoff = datetime.now(UTC) - timedelta(days=7)
    async with get_sessionmaker()() as db:
        sessions = await db.execute(
            delete(AuthSession).where(or_(AuthSession.expires_at < cutoff, AuthSession.revoked_at < cutoff))
        )
        tokens = await db.execute(delete(EmailToken).where(EmailToken.expires_at < cutoff))
        await db.commit()
    if sessions.rowcount or tokens.rowcount:
        log.info("auth_cleanup", sessions=sessions.rowcount, tokens=tokens.rowcount)


async def cleanup_stale_guests() -> None:
    """Delete guest accounts whose sessions are gone (see auth_service.delete_stale_guests)."""
    async with get_sessionmaker()() as db:
        deleted = await auth_service.delete_stale_guests(db)
    if deleted:
        log.info("guest_cleanup", deleted=deleted)


async def pregenerate_daily() -> None:
    """Create today's and tomorrow's daily challenges ahead of the first request."""
    current = today()
    async with get_sessionmaker()() as db:
        try:
            created = await ensure_challenges(db, [current, current + timedelta(days=1)])
        except ServiceUnavailable as exc:  # normal before the first football import
            log.warning("daily_pregenerate_skipped", reason=exc.message)
            return
    if created:
        log.info("daily_pregenerated", created=created)


async def refresh_leaderboards() -> None:
    async with get_sessionmaker()() as db:
        rows = await rebuild_leaderboards(db)
    log.debug("leaderboards_refreshed", rows=rows)
