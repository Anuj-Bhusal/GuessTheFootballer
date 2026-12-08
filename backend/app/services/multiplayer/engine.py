"""The multiplayer game engine, shared by private rooms and matchmaking.

Lifecycle: ``selecting`` -> ``playing`` -> ``completed``.

* **selecting**: a random derangement decides who picks the footballer for whom. Each
  selector picks within the selection timeout; missing picks are filled automatically.
* **playing**: turn-based. On their turn the guesser asks one question about *their own*
  footballer, or makes a final guess. Structured questions are answered instantly from the
  database; free-text questions are answered by the player who selected the footballer.
* **completed**: everyone has solved, failed, forfeited or left (or the round cap was hit).

Every mutation locks the ``game_sessions`` row (``SELECT ... FOR UPDATE``), validates the
phase and turn, applies the change, bumps ``version`` and commits; then per-viewer state
is published. Lock order is always session -> room, so the engine cannot deadlock with
room operations. Actions carry a ``client_action_id`` so retries are idempotent.
"""

from __future__ import annotations

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.game_config import MultiplayerConfig, get_game_config
from app.core.logging import get_logger
from app.models import (
    Answer,
    FinalGuess,
    GameParticipant,
    GameResult,
    GameSession,
    PlayerSelection,
    Question,
    Room,
    RoomPlayer,
    User,
)
from app.services.football.facts import load_facts
from app.services.football.search import ensure_eligible, resolve_guess
from app.services.multiplayer.derangement import random_derangement
from app.services.multiplayer.questions import TEMPLATES, evaluate, render_question, resolve_param
from app.services.stats.service import record_multiplayer_result

log = get_logger(__name__)

ACTIVE_STATUSES = ("selecting", "playing")
# Participants who can still answer free-text questions about the footballer they picked.
AVAILABLE_TO_ANSWER = ("playing", "solved", "failed")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def now_utc() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Limits:
    """Settings snapshotted when a game starts, so config changes never affect a running game."""

    max_questions: int
    max_final_guesses: int
    selection_timeout: int
    turn_timeout: int
    answer_timeout: int
    max_consecutive_timeouts: int
    max_rounds: int
    reveal_selection_to_others: bool
    base_score: int
    question_penalty: int
    wrong_guess_penalty: int
    min_solve_score: int
    solve_order_bonus: tuple[int, ...]

    @classmethod
    def from_config(cls, mp: MultiplayerConfig) -> Limits:
        return cls(
            max_questions=mp.max_questions_per_player, max_final_guesses=mp.max_final_guesses,
            selection_timeout=mp.selection_timeout_seconds, turn_timeout=mp.turn_timeout_seconds,
            answer_timeout=mp.answer_timeout_seconds, max_consecutive_timeouts=mp.max_consecutive_timeouts,
            max_rounds=mp.max_rounds, reveal_selection_to_others=mp.reveal_selection_to_others,
            base_score=mp.base_score, question_penalty=mp.question_penalty,
            wrong_guess_penalty=mp.wrong_guess_penalty, min_solve_score=mp.min_solve_score,
            solve_order_bonus=tuple(mp.solve_order_bonus),
        )

    @classmethod
    def of(cls, session: GameSession) -> Limits:
        stored = dict(session.settings or {})
        defaults = cls.from_config(get_game_config().multiplayer).__dict__
        values = {**defaults, **{k: v for k, v in stored.items() if k in defaults}}
        values["solve_order_bonus"] = tuple(values["solve_order_bonus"])
        return cls(**values)

    def as_json(self) -> dict[str, Any]:
        data = dict(self.__dict__)
        data["solve_order_bonus"] = list(self.solve_order_bonus)
        return data


def solve_score(limits: Limits, questions: int, wrong_guesses: int, solved_order: int) -> int:
    base = max(limits.min_solve_score,
               limits.base_score - limits.question_penalty * questions - limits.wrong_guess_penalty * wrong_guesses)
    bonus = limits.solve_order_bonus[solved_order - 1] if solved_order - 1 < len(limits.solve_order_bonus) else 0
    return base + bonus


# ---------------------------------------------------------------- loading helpers
async def lock_session(db: AsyncSession, session_id: uuid.UUID) -> GameSession:
    session = (await db.execute(select(GameSession).where(GameSession.id == session_id)
                                .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if session is None:
        raise NotFound("Game not found.", code="game_not_found")
    return session


async def participants_of(db: AsyncSession, session_id: uuid.UUID) -> list[GameParticipant]:
    rows = await db.execute(select(GameParticipant).where(GameParticipant.session_id == session_id)
                            .order_by(GameParticipant.seat).execution_options(populate_existing=True))
    return list(rows.scalars())


async def selections_of(db: AsyncSession, session_id: uuid.UUID) -> list[PlayerSelection]:
    rows = await db.execute(select(PlayerSelection).where(PlayerSelection.session_id == session_id)
                            .execution_options(populate_existing=True))
    return list(rows.scalars())


def _member(participants: list[GameParticipant], user_id: uuid.UUID) -> GameParticipant:
    for p in participants:
        if p.user_id == user_id:
            return p
    # Same error as a missing game: non-participants learn nothing about the session.
    raise NotFound("Game not found.", code="game_not_found")


async def _pending_question(db: AsyncSession, session_id: uuid.UUID) -> Question | None:
    return (await db.execute(select(Question).where(Question.session_id == session_id,
                                                    Question.status == "pending")
                             .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()


def _touch(session: GameSession) -> None:
    session.version += 1


# ---------------------------------------------------------------- start
async def start_game(db: AsyncSession, room: Room, members: list[RoomPlayer]) -> GameSession:
    """Create a session for the room's current members (caller holds the room lock and commits)."""
    mp = get_game_config().multiplayer
    if not mp.min_players <= len(members) <= mp.max_players:
        raise Conflict(f"A game needs {mp.min_players} to {mp.max_players} players.", code="wrong_player_count")
    limits = Limits.from_config(mp)
    now = now_utc()
    session = GameSession(room_id=room.id, status="selecting", settings=limits.as_json(), turn_number=0,
                          round_number=0, version=1, phase_deadline=now + timedelta(seconds=limits.selection_timeout))
    db.add(session)
    await db.flush()
    ordered = sorted(members, key=lambda m: m.seat)
    for index, member in enumerate(ordered):
        db.add(GameParticipant(session_id=session.id, user_id=member.user_id, seat=index))
    assignment = random_derangement([m.user_id for m in ordered])
    for selector, target in assignment.items():
        db.add(PlayerSelection(session_id=session.id, selector_user_id=selector, target_user_id=target))
    room.status = "in_game"
    room.expires_at = now + timedelta(minutes=mp.room_idle_ttl_minutes)
    await db.flush()
    log.info("game_started", session_id=str(session.id), players=len(ordered))
    return session


# ---------------------------------------------------------------- selecting
async def _auto_pick(db: AsyncSession, exclude: set[uuid.UUID]) -> uuid.UUID:
    """A random well-known footballer (easy/normal tiers first), never chosen by a client."""
    for tiers in (["easy", "normal"], ["easy", "normal", "hard"]):
        rows = await db.execute(text(
            "SELECT f.player_id FROM football.player_features f JOIN football.players p ON p.id = f.player_id "
            "WHERE p.is_game_eligible AND f.difficulty_tiers && CAST(:tiers AS varchar[])"), {"tiers": tiers})
        ids = [r.player_id for r in rows if r.player_id not in exclude]
        if ids:
            return secrets.choice(ids)
    # Small databases: any guessable player, preferring those whose position is known.
    rows = (await db.execute(text(
        "SELECT p.id, cardinality(f.position_codes) > 0 AS positioned FROM football.players p "
        "JOIN football.player_features f ON f.player_id = p.id WHERE p.is_game_eligible"))).all()
    for positioned_only in (True, False):
        ids = [r.id for r in rows if r.id not in exclude and (r.positioned or not positioned_only)]
        if ids:
            return secrets.choice(ids)
    raise Conflict("No footballers are available. Import football data first.", code="no_footballers")


async def _begin_play(db: AsyncSession, session: GameSession, participants: list[GameParticipant],
                      limits: Limits) -> None:
    playing = [p for p in participants if p.status == "playing"]
    if not playing:
        await _complete(db, session, participants)
        return
    first = secrets.choice(playing)
    session.status = "playing"
    session.started_at = now_utc()
    session.current_turn_user_id = first.user_id
    session.turn_number = 1
    session.round_number = 1
    session.phase_deadline = now_utc() + timedelta(seconds=limits.turn_timeout)


async def select_footballer(db: AsyncSession, session_id: uuid.UUID, user: User, player_id: uuid.UUID) -> GameSession:
    session = await lock_session(db, session_id)
    participants = await participants_of(db, session_id)
    _member(participants, user.id)
    if session.status != "selecting":
        raise Conflict("Footballers have already been chosen.", code="selection_closed")
    await ensure_eligible(db, player_id)
    selections = await selections_of(db, session_id)
    mine = next(s for s in selections if s.selector_user_id == user.id)
    mine.player_id = player_id
    mine.is_auto = False
    mine.selected_at = now_utc()
    if all(s.player_id is not None for s in selections):
        await _begin_play(db, session, participants, Limits.of(session))
    _touch(session)
    await db.commit()
    return session


# ---------------------------------------------------------------- turns
def _next_turn(session: GameSession, participants: list[GameParticipant], limits: Limits) -> GameParticipant | None:
    playing = [p for p in participants if p.status == "playing"]
    if not playing:
        return None
    current_seat = next((p.seat for p in participants if p.user_id == session.current_turn_user_id), -1)
    later = [p for p in playing if p.seat > current_seat]
    if later:
        return later[0]
    session.round_number += 1  # wrapped around the table
    if session.round_number > limits.max_rounds:
        return None
    return playing[0]


async def _advance(db: AsyncSession, session: GameSession, participants: list[GameParticipant],
                   limits: Limits) -> None:
    nxt = _next_turn(session, participants, limits)
    if nxt is None:
        await _complete(db, session, participants)
        return
    session.current_turn_user_id = nxt.user_id
    session.turn_number += 1
    session.phase_deadline = now_utc() + timedelta(seconds=limits.turn_timeout)


def _require_turn(session: GameSession, participant: GameParticipant) -> None:
    if session.status != "playing":
        raise Conflict("The game is not in progress.", code="game_not_playing")
    if participant.status != "playing":
        raise Conflict("You are no longer guessing in this game.", code="not_playing")
    if session.current_turn_user_id != participant.user_id:
        raise Conflict("It is not your turn.", code="not_your_turn")


def clean_free_text(value: str) -> str:
    cleaned = " ".join(_CONTROL_CHARS.sub(" ", value).split())
    if len(cleaned) < 3:
        raise ValidationFailed("Type a question.", code="question_too_short")
    return cleaned[:280]


async def ask_question(db: AsyncSession, session_id: uuid.UUID, user: User, *, client_action_id: uuid.UUID,
                       template_code: str | None = None, param: Any = None,
                       free_text: str | None = None) -> tuple[GameSession, Question]:
    session = await lock_session(db, session_id)
    existing = (await db.execute(select(Question).where(
        Question.session_id == session_id, Question.asker_user_id == user.id,
        Question.client_action_id == client_action_id))).scalar_one_or_none()
    if existing is not None:  # retry of an action that already succeeded
        return session, existing
    participants = await participants_of(db, session_id)
    me = _member(participants, user.id)
    _require_turn(session, me)
    if await _pending_question(db, session_id) is not None:
        raise Conflict("Waiting for an answer.", code="awaiting_answer")
    limits = Limits.of(session)
    if me.questions_asked >= limits.max_questions:
        raise Conflict("You have no questions left. Make a final guess.", code="no_questions_left")
    selection = (await db.execute(select(PlayerSelection).where(
        PlayerSelection.session_id == session_id, PlayerSelection.target_user_id == user.id))).scalar_one()
    now = now_utc()
    if template_code:
        template = TEMPLATES.get(template_code)
        if template is None:
            raise ValidationFailed("Unknown question type.", code="unknown_template")
        resolved = await resolve_param(db, template, param)
        facts = await load_facts(db, selection.player_id)
        value, evidence = evaluate(template, resolved, facts)
        question = Question(session_id=session_id, selection_id=selection.id, asker_user_id=user.id,
                            turn_number=session.turn_number, kind="structured", template_code=template.code,
                            params={"value": resolved.raw, "label": resolved.label},
                            text=render_question(template, resolved), status="answered",
                            client_action_id=client_action_id)
        db.add(question)
        await db.flush()
        db.add(Answer(question_id=question.id, value=value, source="database", evidence=evidence))
        me.questions_asked += 1
        me.consecutive_timeouts = 0
        await _advance(db, session, participants, limits)
    else:
        selector = _member(participants, selection.selector_user_id)
        if selector.status not in AVAILABLE_TO_ANSWER or selector.left_at is not None:
            raise Conflict("The player who chose your footballer has left. Ask a structured question.",
                           code="selector_unavailable")
        deadline = now + timedelta(seconds=limits.answer_timeout)
        question = Question(session_id=session_id, selection_id=selection.id, asker_user_id=user.id,
                            answerer_user_id=selection.selector_user_id, turn_number=session.turn_number,
                            kind="free_text", text=clean_free_text(free_text or ""), status="pending",
                            client_action_id=client_action_id, answer_deadline=deadline)
        db.add(question)
        me.questions_asked += 1
        me.consecutive_timeouts = 0
        session.phase_deadline = deadline  # the turn waits for the selector's answer
    _touch(session)
    await db.commit()
    return session, question


async def answer_question(db: AsyncSession, session_id: uuid.UUID, user: User, question_id: uuid.UUID,
                          value: str) -> GameSession:
    session = await lock_session(db, session_id)
    participants = await participants_of(db, session_id)
    _member(participants, user.id)
    question = (await db.execute(select(Question).where(Question.id == question_id, Question.session_id == session_id)
                                 .with_for_update())).scalar_one_or_none()
    if question is None or question.answerer_user_id != user.id:
        raise NotFound("Question not found.", code="question_not_found")
    if question.status == "answered":
        previous = (await db.execute(select(Answer.value).where(Answer.question_id == question.id))).scalar_one()
        if previous == value:
            return session  # idempotent retry
        raise Conflict("This question has already been answered.", code="already_answered")
    db.add(Answer(question_id=question.id, value=value, source="selector", answered_by_user_id=user.id))
    question.status = "answered"
    await _advance(db, session, participants, Limits.of(session))
    _touch(session)
    await db.commit()
    return session


async def final_guess(db: AsyncSession, session_id: uuid.UUID, user: User, *, client_action_id: uuid.UUID,
                      player_id: uuid.UUID | None, name: str | None) -> tuple[GameSession, FinalGuess]:
    session = await lock_session(db, session_id)
    existing = (await db.execute(select(FinalGuess).where(
        FinalGuess.session_id == session_id, FinalGuess.guesser_user_id == user.id,
        FinalGuess.client_action_id == client_action_id))).scalar_one_or_none()
    if existing is not None:
        return session, existing
    participants = await participants_of(db, session_id)
    me = _member(participants, user.id)
    _require_turn(session, me)
    if await _pending_question(db, session_id) is not None:
        raise Conflict("Waiting for an answer.", code="awaiting_answer")
    picked = await resolve_guess(db, player_id=player_id, name=name)
    selection = (await db.execute(select(PlayerSelection).where(
        PlayerSelection.session_id == session_id, PlayerSelection.target_user_id == user.id))).scalar_one()
    limits = Limits.of(session)
    correct = picked.id == selection.player_id
    guess = FinalGuess(session_id=session_id, selection_id=selection.id, guesser_user_id=user.id,
                       player_id=picked.id, is_correct=correct, turn_number=session.turn_number,
                       client_action_id=client_action_id)
    db.add(guess)
    me.consecutive_timeouts = 0
    if correct:
        me.status = "solved"
        me.solved_order = 1 + sum(1 for p in participants if p.solved_order is not None)
        me.solved_at = now_utc()
        me.score = solve_score(limits, me.questions_asked, me.wrong_guesses, me.solved_order)
    else:
        me.wrong_guesses += 1
        if me.wrong_guesses >= limits.max_final_guesses:
            me.status = "failed"
    await _advance(db, session, participants, limits)
    _touch(session)
    await db.commit()
    return session, guess


# ---------------------------------------------------------------- leaving and timeouts
async def leave_game(db: AsyncSession, session_id: uuid.UUID, user_id: uuid.UUID) -> GameSession | None:
    """Leave (forfeit) an active game. Returns None when there was nothing to do."""
    session = await lock_session(db, session_id)
    if session.status not in ACTIVE_STATUSES:
        return None
    participants = await participants_of(db, session_id)
    me = _member(participants, user_id)
    if me.left_at is not None:
        return None
    me.left_at = now_utc()
    if me.status == "playing":
        me.status = "left"
    limits = Limits.of(session)
    if session.status == "selecting":
        selections = await selections_of(db, session_id)
        mine = next(s for s in selections if s.selector_user_id == user_id)
        if mine.player_id is None:  # their target still gets a footballer
            mine.player_id = await _auto_pick(db, {s.player_id for s in selections if s.player_id})
            mine.is_auto = True
            mine.selected_at = now_utc()
        if not any(p.status == "playing" for p in participants):
            await _complete(db, session, participants)
        elif all(s.player_id is not None for s in selections):
            await _begin_play(db, session, participants, limits)
    else:
        pending = await _pending_question(db, session_id)
        if pending is not None and pending.answerer_user_id == user_id:
            db.add(Answer(question_id=pending.id, value="unknown", source="system"))
            pending.status = "answered"
            await _advance(db, session, participants, limits)
        elif session.current_turn_user_id == user_id:
            if pending is not None:  # the leaver asked; nobody needs to answer any more
                db.add(Answer(question_id=pending.id, value="unknown", source="system"))
                pending.status = "answered"
            await _advance(db, session, participants, limits)
        elif not any(p.status == "playing" for p in participants):
            await _complete(db, session, participants)
    _touch(session)
    await db.commit()
    return session


async def handle_timeout(db: AsyncSession, session_id: uuid.UUID, now: datetime | None = None) -> bool:
    """Apply the consequence of an expired deadline. Safe to call repeatedly or concurrently."""
    now = now or now_utc()
    session = await lock_session(db, session_id)
    if session.status not in ACTIVE_STATUSES or session.phase_deadline is None or session.phase_deadline > now:
        await db.rollback()
        return False
    participants = await participants_of(db, session_id)
    limits = Limits.of(session)
    if session.status == "selecting":
        selections = await selections_of(db, session_id)
        chosen = {s.player_id for s in selections if s.player_id}
        for selection in selections:
            if selection.player_id is None:
                selection.player_id = await _auto_pick(db, chosen)
                selection.is_auto = True
                selection.selected_at = now
                chosen.add(selection.player_id)
        await _begin_play(db, session, participants, limits)
    else:
        pending = await _pending_question(db, session_id)
        if pending is not None:
            db.add(Answer(question_id=pending.id, value="unknown", source="timeout"))
            pending.status = "answered"
        else:
            current = next((p for p in participants if p.user_id == session.current_turn_user_id), None)
            if current is not None and current.status == "playing":
                current.consecutive_timeouts += 1
                if current.consecutive_timeouts >= limits.max_consecutive_timeouts:
                    current.status = "forfeited"
        await _advance(db, session, participants, limits)
    _touch(session)
    await db.commit()
    return True


async def due_sessions(db: AsyncSession, now: datetime | None = None, limit: int = 100) -> list[uuid.UUID]:
    rows = await db.execute(select(GameSession.id).where(
        GameSession.status.in_(ACTIVE_STATUSES), GameSession.phase_deadline <= (now or now_utc()))
        .order_by(GameSession.phase_deadline).limit(limit))
    return list(rows.scalars())


# ---------------------------------------------------------------- completion
def rank_participants(participants: list[GameParticipant]) -> dict[uuid.UUID, int]:
    """Competition ranking ("1224"): higher score first; equal scores share a rank."""
    ordered = sorted(participants, key=lambda p: (-p.score, p.solved_order or 99, p.seat))
    ranks: dict[uuid.UUID, int] = {}
    previous_key: tuple | None = None
    for index, p in enumerate(ordered, start=1):
        key = (p.score, p.status == "solved")
        if key != previous_key:
            rank = index
            previous_key = key
        ranks[p.user_id] = rank
    return ranks


async def _complete(db: AsyncSession, session: GameSession, participants: list[GameParticipant]) -> None:
    now = now_utc()
    session.status = "completed"
    session.completed_at = now
    session.phase_deadline = None
    session.current_turn_user_id = None
    ranks = rank_participants(participants)
    for p in participants:
        solved = p.status == "solved"
        is_winner = solved and ranks[p.user_id] == 1
        db.add(GameResult(session_id=session.id, user_id=p.user_id, rank=ranks[p.user_id], score=p.score,
                          solved=solved, is_winner=is_winner, questions_asked=p.questions_asked,
                          wrong_guesses=p.wrong_guesses))
        await record_multiplayer_result(db, user_id=p.user_id, won=is_winner, solved=solved,
                                        questions_asked=p.questions_asked, score=p.score)
    room = (await db.execute(select(Room).where(Room.id == session.room_id).with_for_update())).scalar_one()
    mp = get_game_config().multiplayer
    if room.kind == "private":
        room.status = "open"
        room.expires_at = now + timedelta(minutes=mp.room_idle_ttl_minutes)
        # Room membership is managed by the rooms service; here everyone simply returns to the lobby.
        members = (await db.execute(select(RoomPlayer).where(
            RoomPlayer.room_id == room.id, RoomPlayer.left_at.is_(None)))).scalars()
        for member in members:
            member.is_ready = member.user_id == room.owner_id
    else:  # matchmade rooms are single-use: release everyone so they can queue again
        room.status = "closed"
        await db.execute(text("UPDATE game.room_players SET left_at = now() WHERE room_id = :r AND left_at IS NULL"),
                         {"r": room.id})
    log.info("game_completed", session_id=str(session.id))


async def active_session_for_room(db: AsyncSession, room_id: uuid.UUID) -> GameSession | None:
    return (await db.execute(select(GameSession).where(
        GameSession.room_id == room_id, GameSession.status.in_(ACTIVE_STATUSES)))).scalar_one_or_none()


async def last_session_for_room(db: AsyncSession, room_id: uuid.UUID) -> GameSession | None:
    return (await db.execute(select(GameSession).where(GameSession.room_id == room_id)
                             .order_by(GameSession.created_at.desc()).limit(1))).scalar_one_or_none()


async def count_active_games(db: AsyncSession) -> int:
    return int((await db.execute(select(func.count()).select_from(GameSession).where(
        GameSession.status.in_(ACTIVE_STATUSES)))).scalar() or 0)
