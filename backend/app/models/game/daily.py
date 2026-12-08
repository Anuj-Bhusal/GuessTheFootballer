"""Daily Contexto challenges and attempts."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import FOOTBALL_SCHEMA, GAME_SCHEMA, Base, uuid_pk
from app.models.common import check_in

GS = GAME_SCHEMA
DIFFICULTY_VALUES = ("easy", "normal", "hard")


class DailyChallenge(Base):
    """The hidden footballer for one (date, difficulty). Never serialised to clients directly."""

    __tablename__ = "daily_challenges"
    __table_args__ = (
        UniqueConstraint("challenge_date", "difficulty"),
        check_in("difficulty", DIFFICULTY_VALUES, nullable=False),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    challenge_date: Mapped[date] = mapped_column(Date)
    difficulty: Mapped[str] = mapped_column(String(8))
    player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{FOOTBALL_SCHEMA}.players.id", ondelete="RESTRICT"), index=True)
    # Size of the eligible pool used for ranking (exposed: "rank 12 of 1,000").
    pool_size: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DailyAttempt(Base):
    __tablename__ = "daily_attempts"
    __table_args__ = (
        UniqueConstraint("user_id", "challenge_id"),
        check_in("status", ["in_progress", "won", "lost", "gave_up"], nullable=False),
        CheckConstraint("guess_count >= 0", name="guess_count_non_negative"),
        Index("ix_daily_attempts_challenge_status", "challenge_id", "status"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), index=True)
    challenge_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.daily_challenges.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), server_default="in_progress")
    guess_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    best_rank: Mapped[int | None] = mapped_column(Integer)
    score: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DailyGuess(Base):
    __tablename__ = "daily_guesses"
    __table_args__ = (
        UniqueConstraint("attempt_id", "player_id"),
        UniqueConstraint("attempt_id", "guess_number"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.daily_attempts.id", ondelete="CASCADE"))
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FOOTBALL_SCHEMA}.players.id", ondelete="RESTRICT"))
    guess_number: Mapped[int] = mapped_column(SmallInteger)
    similarity: Mapped[float] = mapped_column(Float)
    rank: Mapped[int | None] = mapped_column(Integer)
    # Attribute-level feedback exactly as shown to the user (contains no hidden-player identity).
    feedback: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
