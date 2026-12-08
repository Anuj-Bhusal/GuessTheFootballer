"""Server-maintained statistics, achievements and leaderboards."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import GAME_SCHEMA, Base, uuid_pk
from app.models.common import check_in

GS = GAME_SCHEMA

LEADERBOARD_BOARDS = ("daily_score", "daily_wins", "daily_streak", "multiplayer_wins", "multiplayer_score")
LEADERBOARD_PERIODS = ("all_time", "weekly")


class UserStatistics(Base):
    """Only ever updated by the backend inside the transaction that completes a game."""

    __tablename__ = "user_statistics"
    __table_args__ = {"schema": GS}

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), primary_key=True)
    daily_played: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    daily_won: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    daily_lost: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    daily_winning_guesses_total: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    daily_total_score: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    daily_current_streak: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    daily_best_streak: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    daily_last_win_date: Mapped[date | None] = mapped_column(Date)
    mp_played: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    mp_won: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    mp_solved: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    mp_questions_asked: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    mp_total_score: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


class Achievement(Base):
    __tablename__ = "achievements"
    __table_args__ = {"schema": GS}

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(48), unique=True)
    name: Mapped[str] = mapped_column(String(96))
    description: Mapped[str] = mapped_column(Text)
    icon: Mapped[str] = mapped_column(String(32), server_default="trophy")
    sort_order: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))


class UserAchievement(Base):
    __tablename__ = "user_achievements"
    __table_args__ = (
        UniqueConstraint("user_id", "achievement_id"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), index=True)
    achievement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.achievements.id", ondelete="CASCADE"))
    unlocked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LeaderboardEntry(Base):
    """Materialised leaderboard rows, rebuilt periodically by the worker."""

    __tablename__ = "leaderboards"
    __table_args__ = (
        UniqueConstraint("board", "period", "user_id"),
        check_in("board", LEADERBOARD_BOARDS, nullable=False),
        check_in("period", LEADERBOARD_PERIODS, nullable=False),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    board: Mapped[str] = mapped_column(String(24))
    period: Mapped[str] = mapped_column(String(16))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    rank: Mapped[int] = mapped_column(Integer)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
