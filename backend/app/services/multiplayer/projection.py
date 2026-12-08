"""Per-viewer projections of a game.

This module is the single place where game state is turned into something a client sees,
and it enforces secrecy on the server:

* a viewer never receives the footballer selected for *them* (not its id, name, facts, or
  database evidence about it) until the game is over;
* a viewer always sees the footballer *they* selected (they chose it and answer about it);
* other players' footballers are visible only if ``reveal_selection_to_others`` is set;
* evidence behind a database answer is shown only to viewers allowed to see that footballer.
"""

from __future__ import annotations

import uuid

from redis.asyncio import Redis
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.models import Answer, FinalGuess, GameParticipant, GameResult, GameSession, PlayerSelection, Question
from app.repositories.users import public_users
from app.schemas.auth import PublicUser
from app.schemas.multiplayer import (
    AssignmentOut,
    FactSheetOut,
    GameLimitsOut,
    GameStateOut,
    KnownFootballerOut,
    LogEntryOut,
    MeInGameOut,
    ParticipantOut,
    PendingQuestionOut,
    ResultOut,
    SelectionTaskOut,
)
from app.services.football.facts import fact_sheet, load_facts
from app.services.multiplayer.engine import AVAILABLE_TO_ANSWER, Limits
from app.websocket.manager import online_users

FINISHED = ("completed", "abandoned")


class GameSnapshot:
    """Everything needed to project a session, loaded once and reused for every viewer."""

    def __init__(self, session: GameSession, participants: list[GameParticipant],
                 selections: list[PlayerSelection], questions: list[tuple[Question, Answer | None]],
                 guesses: list[FinalGuess], results: list[GameResult], users: dict[uuid.UUID, PublicUser],
                 player_names: dict[uuid.UUID, str], online: set[uuid.UUID]) -> None:
        self.session = session
        self.participants = participants
        self.selections = selections
        self.questions = questions
        self.guesses = guesses
        self.results = results
        self.users = users
        self.player_names = player_names
        self.online = online
        self.limits = Limits.of(session)
        self.by_target = {s.target_user_id: s for s in selections}
        self.by_selector = {s.selector_user_id: s for s in selections}
        self._fact_sheets: dict[uuid.UUID, FactSheetOut] = {}

    @property
    def finished(self) -> bool:
        return self.session.status in FINISHED

    def can_see_footballer_of(self, viewer: uuid.UUID, target: uuid.UUID) -> bool:
        """May ``viewer`` know the footballer that ``target`` must guess?"""
        if self.finished:
            return True
        if viewer == target:
            return False
        selection = self.by_target.get(target)
        if selection is not None and selection.selector_user_id == viewer:
            return True
        return self.limits.reveal_selection_to_others


async def load_snapshot(db: AsyncSession, redis: Redis | None, session_id: uuid.UUID) -> GameSnapshot:
    session = await db.get(GameSession, session_id, populate_existing=True)
    if session is None:
        raise NotFound("Game not found.", code="game_not_found")
    participants = list((await db.execute(select(GameParticipant).where(GameParticipant.session_id == session_id)
                                          .order_by(GameParticipant.seat)
                                          .execution_options(populate_existing=True))).scalars())
    selections = list((await db.execute(select(PlayerSelection).where(PlayerSelection.session_id == session_id)
                                        .execution_options(populate_existing=True))).scalars())
    questions = [(q, a) for q, a in (await db.execute(
        select(Question, Answer).join(Answer, Answer.question_id == Question.id, isouter=True)
        .where(Question.session_id == session_id).order_by(Question.created_at)
        .execution_options(populate_existing=True))).all()]
    guesses = list((await db.execute(select(FinalGuess).where(FinalGuess.session_id == session_id)
                                     .order_by(FinalGuess.created_at))).scalars())
    results = list((await db.execute(select(GameResult).where(GameResult.session_id == session_id))).scalars())
    user_ids = [p.user_id for p in participants]
    player_ids = {s.player_id for s in selections if s.player_id} | {g.player_id for g in guesses}
    names: dict[uuid.UUID, str] = {}
    if player_ids:
        rows = await db.execute(text("SELECT id, coalesce(known_as, full_name) AS name FROM football.players "
                                     "WHERE id = ANY(:ids)"), {"ids": list(player_ids)})
        names = {r.id: r.name for r in rows}
    online: set[uuid.UUID] = set()
    if redis is not None:
        try:
            online = await online_users(redis, user_ids)
        except Exception:  # noqa: BLE001 - presence is cosmetic
            online = set()
    return GameSnapshot(session, participants, selections, questions, guesses, results,
                        await public_users(db, user_ids), names, online)


async def _fact_sheet(db: AsyncSession, snap: GameSnapshot, player_id: uuid.UUID) -> FactSheetOut:
    if player_id not in snap._fact_sheets:
        snap._fact_sheets[player_id] = FactSheetOut(**fact_sheet(await load_facts(db, player_id)))
    return snap._fact_sheets[player_id]


def _phase(snap: GameSnapshot) -> str:
    status = snap.session.status
    if status == "playing":
        pending = any(q.status == "pending" for q, _ in snap.questions)
        return "awaiting_answer" if pending else "asking"
    return status


async def project(db: AsyncSession, snap: GameSnapshot, viewer: uuid.UUID) -> GameStateOut:
    session, limits = snap.session, snap.limits
    me = next((p for p in snap.participants if p.user_id == viewer), None)
    if me is None:
        raise NotFound("Game not found.", code="game_not_found")

    participants = [ParticipantOut(
        user=snap.users[p.user_id], seat=p.seat, status=p.status, questions_asked=p.questions_asked,
        wrong_guesses=p.wrong_guesses, solved_order=p.solved_order, score=p.score, online=p.user_id in snap.online,
        has_selected=bool(snap.by_selector.get(p.user_id) and snap.by_selector[p.user_id].player_id),
        is_turn=session.current_turn_user_id == p.user_id,
    ) for p in snap.participants]

    task = None
    mine = snap.by_selector.get(viewer)
    if mine is not None:
        task = SelectionTaskOut(
            target=snap.users[mine.target_user_id], selected=mine.player_id is not None, is_auto=mine.is_auto,
            footballer=await _fact_sheet(db, snap, mine.player_id) if mine.player_id else None)

    assignment = None
    own = snap.by_target.get(viewer)
    if own is not None:
        # Deliberately carries no footballer data: the viewer is the one guessing it.
        assignment = AssignmentOut(selector=snap.users[own.selector_user_id], ready=own.player_id is not None)

    known = [KnownFootballerOut(target_user_id=s.target_user_id, player_id=s.player_id,
                                name=snap.player_names.get(s.player_id, "?"))
             for s in snap.selections
             if s.player_id and s.target_user_id != viewer and s.selector_user_id != viewer
             and snap.can_see_footballer_of(viewer, s.target_user_id)]
    if snap.finished:
        known = [KnownFootballerOut(target_user_id=s.target_user_id, player_id=s.player_id,
                                    name=snap.player_names.get(s.player_id, "?"))
                 for s in snap.selections if s.player_id]

    log: list[LogEntryOut] = []
    pending_for_me = None
    for q, a in snap.questions:
        allowed = snap.can_see_footballer_of(viewer, q.asker_user_id)
        log.append(LogEntryOut(
            id=q.id, kind="question", user_id=q.asker_user_id, answerer_id=q.answerer_user_id,
            turn_number=q.turn_number, created_at=q.created_at, question_kind=q.kind, text=q.text, status=q.status,
            answer=a.value if a else None, answer_source=a.source if a else None,
            evidence=(a.evidence or None) if a and allowed else None,
        ))
        if q.status == "pending" and q.answerer_user_id == viewer:
            pending_for_me = PendingQuestionOut(id=q.id, asker=snap.users[q.asker_user_id], text=q.text,
                                                deadline=q.answer_deadline)
    for g in snap.guesses:
        log.append(LogEntryOut(id=g.id, kind="guess", user_id=g.guesser_user_id, turn_number=g.turn_number,
                               created_at=g.created_at, guessed_name=snap.player_names.get(g.player_id),
                               is_correct=g.is_correct))
    log.sort(key=lambda e: e.created_at)

    selector_of_me = snap.by_target.get(viewer)
    selector_available = False
    if selector_of_me is not None:
        selector = next(p for p in snap.participants if p.user_id == selector_of_me.selector_user_id)
        selector_available = selector.status in AVAILABLE_TO_ANSWER and selector.left_at is None

    results = None
    if snap.finished:
        by_user = {r.user_id: r for r in snap.results}
        results = []
        for p in snap.participants:
            r = by_user.get(p.user_id)
            selection = snap.by_target.get(p.user_id)
            results.append(ResultOut(
                user=snap.users[p.user_id], rank=r.rank if r else len(snap.participants), score=p.score,
                solved=p.status == "solved", is_winner=bool(r and r.is_winner), questions_asked=p.questions_asked,
                wrong_guesses=p.wrong_guesses,
                footballer=KnownFootballerOut(target_user_id=p.user_id, player_id=selection.player_id,
                                              name=snap.player_names.get(selection.player_id, "?"))
                if selection and selection.player_id else None,
                selected_by=snap.users.get(selection.selector_user_id) if selection else None,
            ))
        results.sort(key=lambda r: (r.rank, -r.score))

    return GameStateOut(
        id=session.id, room_id=session.room_id, status=session.status, phase=_phase(snap), version=session.version,
        phase_deadline=session.phase_deadline, turn_number=session.turn_number, round_number=session.round_number,
        current_turn_user_id=session.current_turn_user_id,
        limits=GameLimitsOut(max_questions=limits.max_questions, max_final_guesses=limits.max_final_guesses,
                             selection_timeout_seconds=limits.selection_timeout,
                             turn_timeout_seconds=limits.turn_timeout, answer_timeout_seconds=limits.answer_timeout),
        me=MeInGameOut(
            user_id=viewer, status=me.status,
            is_my_turn=session.status == "playing" and session.current_turn_user_id == viewer,
            questions_left=max(limits.max_questions - me.questions_asked, 0),
            guesses_left=max(limits.max_final_guesses - me.wrong_guesses, 0) if me.status == "playing" else 0,
            can_ask_free_text=selector_available,
        ),
        participants=participants, selection_task=task, assignment=assignment, known_footballers=known,
        pending_answer=pending_for_me, log=log, results=results,
    )


async def project_for(db: AsyncSession, redis: Redis | None, session_id: uuid.UUID,
                      viewer: uuid.UUID) -> GameStateOut:
    return await project(db, await load_snapshot(db, redis, session_id), viewer)
