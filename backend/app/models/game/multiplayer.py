"""Rooms, matchmaking and the shared multiplayer game engine state.

Random matchmaking and private rooms both produce a ``Room`` and then use exactly the same
``GameSession`` / ``PlayerSelection`` / ``Question`` / ``Answer`` / ``FinalGuess`` tables.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import FOOTBALL_SCHEMA, GAME_SCHEMA, Base, TimestampMixin, uuid_pk
from app.models.common import check_in

GS = GAME_SCHEMA

ACTIVE_SESSION_STATUSES = ("selecting", "playing")


class Room(TimestampMixin, Base):
    __tablename__ = "rooms"
    __table_args__ = (
        check_in("kind", ["private", "matchmade"], nullable=False),
        check_in("status", ["open", "in_game", "closed", "expired"], nullable=False),
        CheckConstraint("max_players BETWEEN 2 AND 5", name="max_players_range"),
        Index("ix_rooms_status_expires", "status", "expires_at"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(8), unique=True)
    invite_token: Mapped[str] = mapped_column(String(32), unique=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16), server_default="private")
    status: Mapped[str] = mapped_column(String(16), server_default="open")
    max_players: Mapped[int] = mapped_column(SmallInteger, server_default=text("5"))
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RoomPlayer(Base):
    __tablename__ = "room_players"
    __table_args__ = (
        UniqueConstraint("room_id", "user_id"),
        # A user is in at most one room at a time.
        Index("uq_room_players_active_user", "user_id", unique=True, postgresql_where=text("left_at IS NULL")),
        Index("uq_room_players_active_seat", "room_id", "seat", unique=True,
              postgresql_where=text("left_at IS NULL")),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.rooms.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"))
    seat: Mapped[int] = mapped_column(SmallInteger)
    is_ready: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MatchmakingTicket(Base):
    """Durable audit record of a matchmaking request. The live queue itself lives in Redis."""

    __tablename__ = "matchmaking_queue"
    __table_args__ = (
        check_in("status", ["waiting", "matched", "cancelled", "expired"], nullable=False),
        Index("uq_matchmaking_queue_waiting_user", "user_id", unique=True,
              postgresql_where=text("status = 'waiting'")),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), server_default="waiting")
    enqueued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    room_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{GS}.rooms.id", ondelete="SET NULL"))
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{GS}.game_sessions.id", ondelete="SET NULL"))


class GameSession(Base):
    __tablename__ = "game_sessions"
    __table_args__ = (
        check_in("status", ["selecting", "playing", "completed", "abandoned"], nullable=False),
        # At most one active session per room.
        Index("uq_game_sessions_active_room", "room_id", unique=True,
              postgresql_where=text("status IN ('selecting', 'playing')")),
        Index("ix_game_sessions_status_deadline", "status", "phase_deadline"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.rooms.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), server_default="selecting")
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    current_turn_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{GS}.users.id", ondelete="SET NULL"))
    turn_number: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    round_number: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    # Deadline of the current phase step: selection phase, current turn, or pending answer.
    phase_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Incremented on every state change; clients use it to discard stale snapshots.
    version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GameParticipant(Base):
    __tablename__ = "game_participants"
    __table_args__ = (
        UniqueConstraint("session_id", "user_id"),
        UniqueConstraint("session_id", "seat"),
        check_in("status", ["playing", "solved", "failed", "forfeited", "left"], nullable=False),
        Index("ix_game_participants_user_status", "user_id", "status"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.game_sessions.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"))
    seat: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(String(16), server_default="playing")
    questions_asked: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    wrong_guesses: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    consecutive_timeouts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    solved_order: Mapped[int | None] = mapped_column(SmallInteger)
    score: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    solved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlayerSelection(Base):
    """Assignment (selector chooses for target) plus the chosen footballer.

    Created atomically for the whole session by the derangement step; ``player_id`` is
    filled in when the selector submits. The target must never receive ``player_id``.
    """

    __tablename__ = "player_selections"
    __table_args__ = (
        UniqueConstraint("session_id", "selector_user_id"),
        UniqueConstraint("session_id", "target_user_id"),
        CheckConstraint("selector_user_id <> target_user_id", name="no_self_assignment"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{GS}.game_sessions.id", ondelete="CASCADE"), index=True)
    selector_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"))
    target_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"))
    player_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FOOTBALL_SCHEMA}.players.id", ondelete="RESTRICT"))
    is_auto: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    selected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("session_id", "asker_user_id", "client_action_id"),
        check_in("kind", ["structured", "free_text"], nullable=False),
        check_in("status", ["pending", "answered"], nullable=False),
        Index("ix_questions_session_created", "session_id", "created_at"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.game_sessions.id", ondelete="CASCADE"))
    selection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{GS}.player_selections.id", ondelete="CASCADE"), index=True)
    asker_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"))
    answerer_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="SET NULL"))
    turn_number: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    template_code: Mapped[str | None] = mapped_column(String(48))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    text: Mapped[str] = mapped_column(String(280))
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    client_action_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    answer_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Answer(Base):
    __tablename__ = "answers"
    __table_args__ = (
        check_in("value", ["yes", "no", "unknown"], nullable=False),
        check_in("source", ["database", "selector", "timeout", "system"], nullable=False),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{GS}.questions.id", ondelete="CASCADE"), unique=True)
    value: Mapped[str] = mapped_column(String(8))
    source: Mapped[str] = mapped_column(String(16))
    answered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{GS}.users.id", ondelete="SET NULL"))
    # Facts that justified a database answer. Only shown to viewers allowed to see the footballer.
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FinalGuess(Base):
    __tablename__ = "final_guesses"
    __table_args__ = (
        UniqueConstraint("session_id", "guesser_user_id", "client_action_id"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{GS}.game_sessions.id", ondelete="CASCADE"), index=True)
    selection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.player_selections.id", ondelete="CASCADE"))
    guesser_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"))
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FOOTBALL_SCHEMA}.players.id", ondelete="RESTRICT"))
    is_correct: Mapped[bool] = mapped_column(Boolean)
    turn_number: Mapped[int] = mapped_column(Integer)
    client_action_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class GameResult(Base):
    __tablename__ = "game_results"
    __table_args__ = (
        UniqueConstraint("session_id", "user_id"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.game_sessions.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="CASCADE"), index=True)
    rank: Mapped[int] = mapped_column(SmallInteger)
    score: Mapped[int] = mapped_column(Integer)
    solved: Mapped[bool] = mapped_column(Boolean)
    is_winner: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    questions_asked: Mapped[int] = mapped_column(SmallInteger)
    wrong_guesses: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
