"""User profile, statistics, achievement and leaderboard models."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.schemas.auth import PublicUser
from app.schemas.common import APIModel

Board = Literal["daily_score", "daily_wins", "daily_streak", "multiplayer_wins", "multiplayer_score"]
Period = Literal["all_time", "weekly"]


class StatisticsOut(APIModel):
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


class AchievementOut(APIModel):
    code: str
    name: str
    description: str
    icon: str
    unlocked_at: datetime | None


class PublicProfileOut(APIModel):
    user: PublicUser
    bio: str | None
    country_code: str | None
    favorite_club: str | None
    member_since: datetime
    statistics: StatisticsOut
    achievements: list[AchievementOut]


class LeaderboardEntryOut(APIModel):
    rank: int
    score: float
    user: PublicUser


class LeaderboardOut(APIModel):
    board: Board
    period: Period
    entries: list[LeaderboardEntryOut]
    me: LeaderboardEntryOut | None
