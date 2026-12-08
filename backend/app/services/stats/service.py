"""User statistics and achievements.

Statistics change only inside the transaction that completes a daily attempt or a
multiplayer game, so they cannot be inflated by repeating API calls: completion is a
one-way state transition guarded by row locks and unique constraints.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Achievement, DailyAttempt, DailyChallenge, UserAchievement, UserStatistics


async def _locked_stats(db: AsyncSession, user_id: uuid.UUID) -> UserStatistics:
    await db.execute(pg_insert(UserStatistics).values(user_id=user_id).on_conflict_do_nothing())
    stats = (await db.execute(select(UserStatistics).where(UserStatistics.user_id == user_id)
                              .with_for_update().execution_options(populate_existing=True))).scalar_one()
    return stats


async def _unlock(db: AsyncSession, user_id: uuid.UUID, codes: list[str]) -> list[str]:
    if not codes:
        return []
    rows = (await db.execute(select(Achievement.id, Achievement.code).where(Achievement.code.in_(codes)))).all()
    unlocked = []
    for achievement_id, code in rows:
        result = await db.execute(pg_insert(UserAchievement).values(user_id=user_id, achievement_id=achievement_id)
                                  .on_conflict_do_nothing())
        if result.rowcount:
            unlocked.append(code)
    return unlocked


STREAK_THRESHOLDS = (3, 7, 30)


async def record_daily_result(db: AsyncSession, *, user_id: uuid.UUID, won: bool, guesses: int, score: int,
                              difficulty: str, challenge_date: date, track_streak: bool = True) -> list[str]:
    """Update daily stats for one finished attempt. Returns newly unlocked achievement codes.

    Streaks are saved for registered accounts only (``track_streak``). A guest's wins are
    still stored as attempts, and :func:`rebuild_daily_streak` turns them into a streak if
    the guest later creates an account.
    """
    stats = await _locked_stats(db, user_id)
    stats.daily_played += 1
    codes: list[str] = []
    if won:
        stats.daily_won += 1
        stats.daily_winning_guesses_total += guesses
        stats.daily_total_score += score
        codes.append("first_daily_win")
        if guesses <= 3:
            codes.append("daily_sniper")
        if difficulty == "hard":
            codes.append("daily_hard_win")
        if track_streak:
            # Streak = consecutive calendar days with at least one daily win (any difficulty).
            if stats.daily_last_win_date == challenge_date:
                pass
            elif stats.daily_last_win_date == challenge_date - timedelta(days=1):
                stats.daily_current_streak += 1
            else:
                stats.daily_current_streak = 1
            if stats.daily_last_win_date is None or challenge_date > stats.daily_last_win_date:
                stats.daily_last_win_date = challenge_date
            stats.daily_best_streak = max(stats.daily_best_streak, stats.daily_current_streak)
            codes += [f"daily_streak_{t}" for t in STREAK_THRESHOLDS if stats.daily_current_streak >= t]
    else:
        stats.daily_lost += 1
    return await _unlock(db, user_id, codes)


async def rebuild_daily_streak(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    """Recompute the daily streak from the account's won attempts (used when a guest signs up).

    Returns newly unlocked achievement codes. The caller commits.
    """
    won_dates = sorted({d for (d,) in await db.execute(
        select(DailyChallenge.challenge_date)
        .join(DailyAttempt, DailyAttempt.challenge_id == DailyChallenge.id)
        .where(DailyAttempt.user_id == user_id, DailyAttempt.status == "won"))})
    stats = await _locked_stats(db, user_id)
    current = best = 0
    previous: date | None = None
    for day in won_dates:
        current = current + 1 if previous is not None and day == previous + timedelta(days=1) else 1
        best = max(best, current)
        previous = day
    stats.daily_current_streak = current
    stats.daily_last_win_date = previous
    stats.daily_best_streak = max(stats.daily_best_streak, best)
    return await _unlock(db, user_id, [f"daily_streak_{t}" for t in STREAK_THRESHOLDS if best >= t])


async def record_multiplayer_result(db: AsyncSession, *, user_id: uuid.UUID, won: bool, solved: bool,
                                    questions_asked: int, score: int) -> list[str]:
    stats = await _locked_stats(db, user_id)
    stats.mp_played += 1
    stats.mp_questions_asked += questions_asked
    stats.mp_total_score += score
    codes = ["mp_first_game"]
    if solved:
        stats.mp_solved += 1
        if questions_asked <= 5:
            codes.append("mp_mind_reader")
    if won:
        stats.mp_won += 1
        codes.append("mp_first_win")
        if stats.mp_won >= 10:
            codes.append("mp_wins_10")
    return await _unlock(db, user_id, codes)


@dataclass
class StatisticsView:
    daily_played: int
    daily_won: int
    daily_lost: int
    daily_completion_rate: float
    daily_average_guesses: float | None
    daily_current_streak: int
    daily_best_streak: int
    daily_total_score: int
    mp_played: int
    mp_won: int
    mp_win_rate: float
    mp_correct_guesses: int
    mp_questions_asked: int
    mp_total_score: int
    games_played: int
    games_won: int
    games_lost: int


def effective_streak(stats: UserStatistics, today: date) -> int:
    """A streak is broken once a full day passes without a win."""
    if stats.daily_last_win_date is None or stats.daily_last_win_date < today - timedelta(days=1):
        return 0
    return stats.daily_current_streak


async def get_statistics(db: AsyncSession, user_id: uuid.UUID, today: date) -> StatisticsView:
    stats = (await db.execute(select(UserStatistics).where(UserStatistics.user_id == user_id))).scalar_one_or_none()
    stats = stats or UserStatistics(user_id=user_id, daily_played=0, daily_won=0, daily_lost=0,
                                    daily_winning_guesses_total=0, daily_total_score=0, daily_current_streak=0,
                                    daily_best_streak=0, mp_played=0, mp_won=0, mp_solved=0,
                                    mp_questions_asked=0, mp_total_score=0)
    return StatisticsView(
        daily_played=stats.daily_played,
        daily_won=stats.daily_won,
        daily_lost=stats.daily_lost,
        daily_completion_rate=round(stats.daily_won / stats.daily_played, 3) if stats.daily_played else 0.0,
        daily_average_guesses=round(stats.daily_winning_guesses_total / stats.daily_won, 2) if stats.daily_won
        else None,
        daily_current_streak=effective_streak(stats, today),
        daily_best_streak=stats.daily_best_streak,
        daily_total_score=stats.daily_total_score,
        mp_played=stats.mp_played,
        mp_won=stats.mp_won,
        mp_win_rate=round(stats.mp_won / stats.mp_played, 3) if stats.mp_played else 0.0,
        mp_correct_guesses=stats.mp_solved,
        mp_questions_asked=stats.mp_questions_asked,
        mp_total_score=stats.mp_total_score,
        games_played=stats.daily_played + stats.mp_played,
        games_won=stats.daily_won + stats.mp_won,
        games_lost=stats.daily_lost + (stats.mp_played - stats.mp_won),
    )
