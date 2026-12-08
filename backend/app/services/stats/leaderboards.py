"""Leaderboards, materialised by the worker from server-recorded results.

Scores come only from ``user_statistics``, ``daily_attempts`` and ``game_results``, which are
written by the backend when a game completes, so clients cannot submit scores. Each board
is rebuilt in one transaction (delete + insert), so readers never see half a board. Only
registered accounts are ranked: guests play, but do not appear on the boards.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LeaderboardEntry
from app.models.game.stats import LEADERBOARD_BOARDS, LEADERBOARD_PERIODS
from app.repositories.users import public_users
from app.schemas.auth import PublicUser

# board -> period -> SQL selecting (user_id, score) rows with score > 0.
BOARD_SQL: dict[str, dict[str, str]] = {
    "daily_score": {
        "all_time": "SELECT user_id, daily_total_score AS score FROM game.user_statistics",
        "weekly": "SELECT user_id, sum(score) AS score FROM game.daily_attempts "
                  "WHERE status = 'won' AND completed_at >= now() - interval '7 days' GROUP BY user_id",
    },
    "daily_wins": {
        "all_time": "SELECT user_id, daily_won AS score FROM game.user_statistics",
        "weekly": "SELECT user_id, count(*) AS score FROM game.daily_attempts "
                  "WHERE status = 'won' AND completed_at >= now() - interval '7 days' GROUP BY user_id",
    },
    "daily_streak": {
        "all_time": "SELECT user_id, daily_best_streak AS score FROM game.user_statistics",
        # Weekly = streaks still alive right now.
        "weekly": "SELECT user_id, daily_current_streak AS score FROM game.user_statistics "
                  "WHERE daily_last_win_date >= (now() AT TIME ZONE 'UTC')::date - 1",
    },
    "multiplayer_wins": {
        "all_time": "SELECT user_id, mp_won AS score FROM game.user_statistics",
        "weekly": "SELECT user_id, count(*) AS score FROM game.game_results "
                  "WHERE is_winner AND created_at >= now() - interval '7 days' GROUP BY user_id",
    },
    "multiplayer_score": {
        "all_time": "SELECT user_id, mp_total_score AS score FROM game.user_statistics",
        "weekly": "SELECT user_id, sum(score) AS score FROM game.game_results "
                  "WHERE created_at >= now() - interval '7 days' GROUP BY user_id",
    },
}

MAX_ROWS = 1000


async def refresh_leaderboards(db: AsyncSession) -> int:
    """Rebuild every board. Returns the number of rows written."""
    total = 0
    for board in LEADERBOARD_BOARDS:
        for period in LEADERBOARD_PERIODS:
            await db.execute(text("DELETE FROM game.leaderboards WHERE board = :b AND period = :p"),
                             {"b": board, "p": period})
            result = await db.execute(text(
                f"""
                INSERT INTO game.leaderboards (id, board, period, user_id, score, rank, computed_at)
                SELECT gen_random_uuid(), :b, :p, s.user_id, s.score,
                       rank() OVER (ORDER BY s.score DESC), now()
                FROM ({BOARD_SQL[board][period]}) s
                JOIN game.users u ON u.id = s.user_id AND u.is_active AND NOT u.is_guest
                WHERE s.score > 0
                ORDER BY s.score DESC, s.user_id
                LIMIT {MAX_ROWS}
                """), {"b": board, "p": period})  # noqa: S608 - SQL fragments are module constants
            total += result.rowcount or 0
    await db.commit()
    return total


@dataclass
class LeaderboardRow:
    rank: int
    score: float
    user: PublicUser


async def get_leaderboard(db: AsyncSession, board: str, period: str, limit: int,
                          viewer_id: uuid.UUID | None) -> tuple[list[LeaderboardRow], LeaderboardRow | None]:
    rows = (await db.execute(
        select(LeaderboardEntry).where(LeaderboardEntry.board == board, LeaderboardEntry.period == period)
        .order_by(LeaderboardEntry.rank, LeaderboardEntry.user_id).limit(limit)
    )).scalars().all()
    me_row = None
    if viewer_id is not None:
        me_row = (await db.execute(select(LeaderboardEntry).where(
            LeaderboardEntry.board == board, LeaderboardEntry.period == period,
            LeaderboardEntry.user_id == viewer_id))).scalar_one_or_none()
    users = await public_users(db, [r.user_id for r in rows] + ([viewer_id] if me_row else []))
    entries = [LeaderboardRow(rank=r.rank, score=r.score, user=users[r.user_id]) for r in rows if r.user_id in users]
    me = LeaderboardRow(rank=me_row.rank, score=me_row.score, user=users[me_row.user_id]) if me_row else None
    return entries, me
