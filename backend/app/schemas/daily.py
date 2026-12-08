"""Daily Contexto request/response models."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import APIModel

DailyStatus = Literal["not_started", "in_progress", "won", "lost", "gave_up"]
Difficulty = Literal["easy", "normal", "hard"]


class DailyGuessIn(APIModel):
    """Either ``player_id`` (picked from autocomplete) or free-text ``name``."""

    player_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=100)

    @model_validator(mode="after")
    def _one_of(self) -> DailyGuessIn:
        if self.player_id is None and not self.name:
            raise ValueError("provide player_id or name")
        return self


class PlayerSuggestionOut(APIModel):
    id: uuid.UUID
    name: str
    birth_year: int | None
    nationality: str | None
    position: str | None
    matched_alias: str | None = None


class AttributeFeedbackOut(APIModel):
    key: str
    label: str
    status: Literal["match", "close", "miss", "unknown"]
    hint: str | None = None
    direction: Literal["same", "earlier", "later"] | None = None


class GuessOut(APIModel):
    guess_number: int
    player_id: uuid.UUID
    name: str
    similarity: float
    rank: int | None
    temperature: str
    attributes: list[AttributeFeedbackOut]
    is_correct: bool
    created_at: datetime


class AnswerOut(APIModel):
    """The hidden footballer, only ever returned once the attempt is over (or the day has passed)."""

    id: uuid.UUID
    name: str
    description: str | None
    born: str | None
    nationalities: list[str]
    positions: list[str]
    clubs: list[str]
    national_teams: list[str]
    awards: list[str]


class DailyStateOut(APIModel):
    date: date
    difficulty: Difficulty
    status: DailyStatus
    playable: bool
    max_attempts: int
    guess_count: int
    guesses_left: int
    pool_size: int
    best_rank: int | None
    score: int
    hint_detail: Literal["full", "partial", "minimal"]
    guesses: list[GuessOut]
    answer: AnswerOut | None
    next_reset_at: datetime


class DailySummaryOut(APIModel):
    difficulty: Difficulty
    status: DailyStatus
    max_attempts: int
    guess_count: int
    best_rank: int | None
    score: int


class DailyOverviewOut(APIModel):
    date: date
    next_reset_at: datetime
    current_streak: int
    difficulties: list[DailySummaryOut]


class GuessResultOut(APIModel):
    guess: GuessOut
    state: DailyStateOut
    unlocked_achievements: list[str]


class DailyHistoryItemOut(APIModel):
    date: date
    difficulty: Difficulty
    status: DailyStatus
    guess_count: int
    best_rank: int | None
    score: int
    answer_name: str | None
