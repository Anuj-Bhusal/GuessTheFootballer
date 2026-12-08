"""Multiplayer game actions. Only participants can see or act on a game.

Every response is the caller's own projection; the footballer the caller must guess is
never included until the game is over.
"""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from app.core.rate_limit import rate_limit
from app.db.redis import get_redis
from app.db.session import get_db
from app.models import Answer, GameParticipant, GameSession, User
from app.schemas.common import ERROR_RESPONSES, Message
from app.schemas.daily import PlayerSuggestionOut
from app.schemas.multiplayer import (
    ActionResultOut,
    AnswerIn,
    AskIn,
    FinalGuessIn,
    GameStateOut,
    OptionOut,
    SelectIn,
    TemplateCatalogueOut,
    TemplateOut,
)
from app.security.deps import get_current_user
from app.services.activity import mark_multiplayer_activity
from app.services.football.lookup import lookup
from app.services.football.search import search_players
from app.services.multiplayer import engine
from app.services.multiplayer.notify import notify_game, notify_room
from app.services.multiplayer.projection import project_for
from app.services.multiplayer.questions import static_options, template_catalogue

router = APIRouter(prefix="/games", tags=["games"], responses=ERROR_RESPONSES,
                   dependencies=[Depends(mark_multiplayer_activity)])


async def _require_participant(db: AsyncSession, session_id: uuid.UUID, user: User) -> None:
    found = (await db.execute(select(GameParticipant.id).where(
        GameParticipant.session_id == session_id, GameParticipant.user_id == user.id))).first()
    if found is None:
        raise NotFound("Game not found.", code="game_not_found")


@router.get("/question-templates", response_model=TemplateCatalogueOut)
async def question_templates(_: User = Depends(get_current_user)) -> TemplateCatalogueOut:
    return TemplateCatalogueOut(
        templates=[TemplateOut(**t) for t in template_catalogue()],
        options={k: [OptionOut(**o) for o in v] for k, v in static_options().items()},
    )


@router.get("/current", response_model=GameStateOut | None, summary="Your active game, or null")
async def current_game(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                       redis: Redis = Depends(get_redis)) -> GameStateOut | None:
    # Having no active game is the normal case, so it is `200 null` rather than a 404 that
    # browsers would log as a failed request on every page view.
    row = (await db.execute(select(GameSession.id).join(
        GameParticipant, GameParticipant.session_id == GameSession.id).where(
        GameParticipant.user_id == user.id, GameParticipant.left_at.is_(None),
        GameSession.status.in_(engine.ACTIVE_STATUSES)))).first()
    if row is None:
        return None
    return await project_for(db, redis, row.id, user.id)


@router.get("/{session_id}", response_model=GameStateOut)
async def get_game(session_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                   redis: Redis = Depends(get_redis)) -> GameStateOut:
    return await project_for(db, redis, session_id, user.id)


@router.get("/{session_id}/search", response_model=list[PlayerSuggestionOut],
            dependencies=[Depends(rate_limit("game_search", 120, 60, by="user"))])
async def search(session_id: uuid.UUID, q: str = Query(min_length=2, max_length=100),
                 limit: int = Query(8, ge=1, le=10), user: User = Depends(get_current_user),
                 db: AsyncSession = Depends(get_db)):
    """Footballer autocomplete for selecting and guessing (participants only)."""
    await _require_participant(db, session_id, user)
    return await search_players(db, q, limit)


@router.get("/{session_id}/options/{kind}", response_model=list[OptionOut],
            dependencies=[Depends(rate_limit("game_options", 120, 60, by="user"))])
async def options(session_id: uuid.UUID, kind: Literal["country", "club", "league", "trophy"],
                  q: str = Query(min_length=2, max_length=100), user: User = Depends(get_current_user),
                  db: AsyncSession = Depends(get_db)):
    """Values for structured-question parameters (countries, clubs, leagues, awards)."""
    await _require_participant(db, session_id, user)
    return await lookup(db, kind, q)


@router.post("/{session_id}/selection", response_model=ActionResultOut,
             dependencies=[Depends(rate_limit("game_action", 60, 60, by="user"))])
async def select_footballer(session_id: uuid.UUID, body: SelectIn, user: User = Depends(get_current_user),
                 db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> ActionResultOut:
    session = await engine.select_footballer(db, session_id, user, body.player_id)
    await notify_game(redis, session_id)
    return ActionResultOut(version=session.version)


@router.post("/{session_id}/questions", response_model=ActionResultOut,
             dependencies=[Depends(rate_limit("game_action", 60, 60, by="user"))])
async def ask(session_id: uuid.UUID, body: AskIn, user: User = Depends(get_current_user),
              db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> ActionResultOut:
    session, question = await engine.ask_question(
        db, session_id, user, client_action_id=body.client_action_id, template_code=body.template_code,
        param=body.param, free_text=body.text)
    await notify_game(redis, session_id)
    answer = None
    if question.kind == "structured":
        answer = (await db.execute(select(Answer.value).where(Answer.question_id == question.id))).scalar_one_or_none()
    await _notify_room_if_finished(redis, session)
    return ActionResultOut(version=session.version, question_id=question.id, answer=answer)


@router.post("/{session_id}/questions/{question_id}/answer", response_model=ActionResultOut,
             dependencies=[Depends(rate_limit("game_action", 60, 60, by="user"))])
async def answer(session_id: uuid.UUID, question_id: uuid.UUID, body: AnswerIn,
                 user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                 redis: Redis = Depends(get_redis)) -> ActionResultOut:
    session = await engine.answer_question(db, session_id, user, question_id, body.value)
    await notify_game(redis, session_id)
    await _notify_room_if_finished(redis, session)
    return ActionResultOut(version=session.version, question_id=question_id, answer=body.value)


@router.post("/{session_id}/guess", response_model=ActionResultOut,
             dependencies=[Depends(rate_limit("game_action", 60, 60, by="user"))])
async def guess(session_id: uuid.UUID, body: FinalGuessIn, user: User = Depends(get_current_user),
                db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)) -> ActionResultOut:
    session, result = await engine.final_guess(db, session_id, user, client_action_id=body.client_action_id,
                                               player_id=body.player_id, name=body.name)
    await notify_game(redis, session_id)
    await _notify_room_if_finished(redis, session)
    return ActionResultOut(version=session.version, correct=result.is_correct)


@router.post("/{session_id}/leave", response_model=Message)
async def leave(session_id: uuid.UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db),
                redis: Redis = Depends(get_redis)) -> Message:
    """Forfeit the game. In a private room you stay in the lobby for the next game."""
    await _require_participant(db, session_id, user)
    session = await engine.leave_game(db, session_id, user.id)
    if session is not None:
        await notify_game(redis, session_id)
        await _notify_room_if_finished(redis, session)
    return Message(message="You left the game.")


async def _notify_room_if_finished(redis: Redis, session) -> None:
    if session.status in ("completed", "abandoned"):
        await notify_room(redis, session.room_id)
