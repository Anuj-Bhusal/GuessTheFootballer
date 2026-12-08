"""Rooms, matchmaking and multiplayer game models.

``GameStateOut`` is always a *per-viewer projection*: the server builds it separately for
each participant, and it never contains the footballer that the viewer must guess.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from app.schemas.auth import PublicUser
from app.schemas.common import APIModel

AnswerValue = Literal["yes", "no", "unknown"]


# ---------------------------------------------------------------- rooms
class RoomCreateIn(APIModel):
    max_players: int = Field(default=5, ge=2, le=5)


class RoomJoinIn(APIModel):
    code: str | None = Field(default=None, min_length=4, max_length=12)
    invite_token: str | None = Field(default=None, min_length=16, max_length=64)

    @model_validator(mode="after")
    def _one_of(self) -> RoomJoinIn:
        if bool(self.code) == bool(self.invite_token):
            raise ValueError("provide either code or invite_token")
        return self


class RoomReadyIn(APIModel):
    ready: bool


class RoomUpdateIn(APIModel):
    max_players: int = Field(ge=2, le=5)


class RoomKickIn(APIModel):
    user_id: uuid.UUID


class RoomMemberOut(APIModel):
    user: PublicUser
    seat: int
    is_ready: bool
    is_owner: bool
    online: bool


class RoomOut(APIModel):
    id: uuid.UUID
    code: str
    invite_token: str
    kind: Literal["private", "matchmade"]
    status: Literal["open", "in_game", "closed", "expired"]
    max_players: int
    owner_id: uuid.UUID
    members: list[RoomMemberOut]
    active_session_id: uuid.UUID | None
    last_session_id: uuid.UUID | None
    can_start: bool
    expires_at: datetime


# ---------------------------------------------------------------- matchmaking
class MatchmakingStatusOut(APIModel):
    status: Literal["idle", "waiting", "matched"]
    waiting_since: datetime | None = None
    players_waiting: int = 0
    room_id: uuid.UUID | None = None
    session_id: uuid.UUID | None = None


# ---------------------------------------------------------------- game actions
class SelectIn(APIModel):
    player_id: uuid.UUID


class AskIn(APIModel):
    """A structured question (``template_code`` + ``param``) or a free-text question (``text``)."""

    client_action_id: uuid.UUID
    template_code: str | None = Field(default=None, max_length=48)
    param: str | int | None = None
    text: str | None = Field(default=None, min_length=3, max_length=280)

    @model_validator(mode="after")
    def _one_of(self) -> AskIn:
        if bool(self.template_code) == bool(self.text):
            raise ValueError("provide either template_code or text")
        return self


class AnswerIn(APIModel):
    value: AnswerValue


class FinalGuessIn(APIModel):
    client_action_id: uuid.UUID
    player_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=100)

    @model_validator(mode="after")
    def _one_of(self) -> FinalGuessIn:
        if self.player_id is None and not self.name:
            raise ValueError("provide player_id or name")
        return self


class ActionResultOut(APIModel):
    ok: bool = True
    version: int
    question_id: uuid.UUID | None = None
    answer: AnswerValue | None = None
    correct: bool | None = None


class OptionOut(APIModel):
    value: str
    label: str
    detail: str | None = None


class TemplateOut(APIModel):
    code: str
    group: str
    label: str
    text: str
    param: str | None


class TemplateCatalogueOut(APIModel):
    templates: list[TemplateOut]
    options: dict[str, list[OptionOut]]


# ---------------------------------------------------------------- game state (per viewer)
class FactSheetOut(APIModel):
    id: uuid.UUID
    name: str
    full_name: str | None = None
    description: str | None = None
    biography: str | None = None
    born: str | None = None
    birth_place: str | None = None
    deceased: bool | None = None
    playing_status: str | None = None
    height_cm: int | None = None
    preferred_foot: str | None = None
    nationalities: list[str] = []
    positions: list[str] = []
    clubs: list[dict[str, Any]] = []
    national_teams: list[dict[str, Any]] = []
    awards: list[str] = []
    source_note: str | None = None


class ParticipantOut(APIModel):
    user: PublicUser
    seat: int
    status: Literal["playing", "solved", "failed", "forfeited", "left"]
    questions_asked: int
    wrong_guesses: int
    solved_order: int | None
    score: int
    online: bool
    has_selected: bool  # whether this participant has chosen the footballer they were assigned to pick
    is_turn: bool


class SelectionTaskOut(APIModel):
    """The footballer the viewer chooses for someone else. Visible to the viewer (the selector)."""

    target: PublicUser
    selected: bool
    is_auto: bool
    footballer: FactSheetOut | None


class AssignmentOut(APIModel):
    """Who picks the viewer's footballer. Never contains the footballer."""

    selector: PublicUser
    ready: bool


class KnownFootballerOut(APIModel):
    target_user_id: uuid.UUID
    player_id: uuid.UUID
    name: str


class LogEntryOut(APIModel):
    id: uuid.UUID
    kind: Literal["question", "guess"]
    user_id: uuid.UUID  # asker / guesser
    answerer_id: uuid.UUID | None = None
    turn_number: int
    created_at: datetime
    question_kind: Literal["structured", "free_text"] | None = None
    text: str | None = None
    status: Literal["pending", "answered"] | None = None
    answer: AnswerValue | None = None
    answer_source: str | None = None
    evidence: dict[str, Any] | None = None  # only for viewers allowed to know the footballer
    guessed_name: str | None = None
    is_correct: bool | None = None


class PendingQuestionOut(APIModel):
    id: uuid.UUID
    asker: PublicUser
    text: str
    deadline: datetime | None


class MeInGameOut(APIModel):
    user_id: uuid.UUID
    status: str
    is_my_turn: bool
    questions_left: int
    guesses_left: int
    can_ask_free_text: bool


class GameLimitsOut(APIModel):
    max_questions: int
    max_final_guesses: int
    selection_timeout_seconds: int
    turn_timeout_seconds: int
    answer_timeout_seconds: int


class ResultOut(APIModel):
    user: PublicUser
    rank: int
    score: int
    solved: bool
    is_winner: bool
    questions_asked: int
    wrong_guesses: int
    footballer: KnownFootballerOut | None
    selected_by: PublicUser | None


class GameStateOut(APIModel):
    id: uuid.UUID
    room_id: uuid.UUID
    status: Literal["selecting", "playing", "completed", "abandoned"]
    phase: Literal["selecting", "asking", "awaiting_answer", "completed", "abandoned"]
    version: int
    phase_deadline: datetime | None
    turn_number: int
    round_number: int
    current_turn_user_id: uuid.UUID | None
    limits: GameLimitsOut
    me: MeInGameOut
    participants: list[ParticipantOut]
    selection_task: SelectionTaskOut | None
    assignment: AssignmentOut | None
    known_footballers: list[KnownFootballerOut]
    pending_answer: PendingQuestionOut | None
    log: list[LogEntryOut]
    results: list[ResultOut] | None
