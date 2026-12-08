"""Choosing and storing the hidden footballer for each (date, difficulty).

The choice is deterministic for a given secret, date and pool (so every backend instance
agrees) yet unpredictable without ``DAILY_SEED_SECRET``: candidates are ordered by an
HMAC of (date, difficulty, player id) and the lowest wins. Answers used within
``recent_answer_exclusion_days`` of the date, in any difficulty, are skipped.

Creation is serialised per date with a transaction-scoped advisory lock, and the unique
(date, difficulty) constraint makes the row the single source of truth afterwards: a
later features rebuild can never silently change a day's answer.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable
from app.core.game_config import DIFFICULTIES, DailyConfig, get_game_config
from app.core.logging import get_logger
from app.models import DailyChallenge

log = get_logger(__name__)


def daily_timezone(config: DailyConfig | None = None) -> ZoneInfo:
    return ZoneInfo((config or get_game_config().daily).timezone)


def today(config: DailyConfig | None = None, now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(daily_timezone(config)).date()


def next_reset(config: DailyConfig | None = None, now: datetime | None = None) -> datetime:
    tz = daily_timezone(config)
    local_now = (now or datetime.now(UTC)).astimezone(tz)
    tomorrow = local_now.date() + timedelta(days=1)
    return datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=tz).astimezone(UTC)


def _order_key(secret: bytes, challenge_date: date, difficulty: str, player_id: uuid.UUID) -> str:
    message = f"{challenge_date.isoformat()}|{difficulty}|{player_id}".encode()
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def choose(candidates: list[uuid.UUID], secret: bytes, challenge_date: date, difficulty: str) -> uuid.UUID | None:
    if not candidates:
        return None
    return min(candidates, key=lambda pid: _order_key(secret, challenge_date, difficulty, pid))


async def _candidates(db: AsyncSession, difficulty: str | None, exclude: set[uuid.UUID]) -> list[uuid.UUID]:
    sql = """
        SELECT f.player_id FROM football.player_features f
        JOIN football.players p ON p.id = f.player_id
        WHERE p.is_game_eligible AND p.merged_into_id IS NULL
    """
    params: dict = {}
    if difficulty is not None:
        sql += " AND :difficulty = ANY(f.difficulty_tiers)"
        params["difficulty"] = difficulty
    else:
        # Relaxed selection (tiny database): still only players whose position is known.
        sql += " AND cardinality(f.position_codes) > 0"
    rows = await db.execute(text(sql), params)
    return [r.player_id for r in rows if r.player_id not in exclude]


async def _recent_answers(db: AsyncSession, challenge_date: date, window_days: int) -> set[uuid.UUID]:
    rows = await db.execute(
        select(DailyChallenge.player_id).where(
            DailyChallenge.challenge_date > challenge_date - timedelta(days=window_days),
            DailyChallenge.challenge_date < challenge_date + timedelta(days=window_days),
        )
    )
    return set(rows.scalars())


async def pick_answer(db: AsyncSession, challenge_date: date, difficulty: str,
                      config: DailyConfig | None = None) -> uuid.UUID:
    config = config or get_game_config().daily
    secret = get_settings().daily_secret
    recent = await _recent_answers(db, challenge_date, config.recent_answer_exclusion_days)
    same_day = set((await db.execute(select(DailyChallenge.player_id)
                                     .where(DailyChallenge.challenge_date == challenge_date))).scalars())
    # Progressively relax constraints so a small database still produces a challenge.
    for tier, exclude in ((difficulty, recent), (difficulty, same_day), (None, same_day), (None, set())):
        chosen = choose(await _candidates(db, tier, exclude), secret, challenge_date, difficulty)
        if chosen is not None:
            if tier is None or exclude is not recent:
                log.warning("daily_selection_relaxed", date=str(challenge_date), difficulty=difficulty,
                            tier=tier, excluded=len(exclude))
            return chosen
    raise ServiceUnavailable("The daily challenge is not available yet: no footballers have been imported.",
                             code="daily_unavailable")


async def eligible_pool_size(db: AsyncSession) -> int:
    return int((await db.execute(text(
        "SELECT count(*) FROM football.players WHERE is_game_eligible AND merged_into_id IS NULL"))).scalar() or 0)


async def get_challenge(db: AsyncSession, challenge_date: date, difficulty: str) -> DailyChallenge | None:
    return (await db.execute(select(DailyChallenge).where(
        DailyChallenge.challenge_date == challenge_date, DailyChallenge.difficulty == difficulty))).scalar_one_or_none()


async def get_or_create_challenge(db: AsyncSession, challenge_date: date, difficulty: str) -> DailyChallenge:
    """Return the challenge, creating it (and committing) on first use."""
    if difficulty not in DIFFICULTIES:
        raise ValueError(f"unknown difficulty {difficulty!r}")
    existing = await get_challenge(db, challenge_date, difficulty)
    if existing is not None:
        return existing
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
                     {"key": f"daily:{challenge_date.isoformat()}"})
    existing = await get_challenge(db, challenge_date, difficulty)
    if existing is None:
        player_id = await pick_answer(db, challenge_date, difficulty)
        existing = DailyChallenge(challenge_date=challenge_date, difficulty=difficulty, player_id=player_id,
                                  pool_size=await eligible_pool_size(db))
        db.add(existing)
        await db.flush()
        log.info("daily_challenge_created", date=str(challenge_date), difficulty=difficulty)
    await db.commit()
    return existing


async def ensure_challenges(db: AsyncSession, dates: list[date]) -> int:
    """Pre-generate challenges (used by the worker). Returns how many were created."""
    created = 0
    for challenge_date in dates:
        for difficulty in DIFFICULTIES:
            if await get_challenge(db, challenge_date, difficulty) is None:
                await get_or_create_challenge(db, challenge_date, difficulty)
                created += 1
    return created
