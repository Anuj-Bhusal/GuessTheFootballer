"""Gameplay tunables.

Every number that shapes gameplay lives here so it can be changed without code edits.
Override any subset with the GAME_CONFIG_JSON environment variable, e.g.

    GAME_CONFIG_JSON='{"similarity": {"weights": {"club_history": 0.25}}}'

Nested objects are merged key-by-key with the defaults below.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.core.config import get_settings

Difficulty = Literal["easy", "normal", "hard"]
DIFFICULTIES: tuple[Difficulty, ...] = ("easy", "normal", "hard")


class SimilarityWeights(BaseModel):
    position: float = 0.15
    nationality: float = 0.15
    continent: float = 0.05
    league_history: float = 0.20
    club_history: float = 0.20
    era: float = 0.10
    international: float = 0.10
    honours: float = 0.05

    @model_validator(mode="after")
    def _non_negative(self) -> SimilarityWeights:
        for name, value in self.model_dump().items():
            if value < 0:
                raise ValueError(f"similarity weight {name} must be >= 0")
        if sum(self.model_dump().values()) <= 0:
            raise ValueError("at least one similarity weight must be positive")
        return self


class SimilarityConfig(BaseModel):
    weights: SimilarityWeights = Field(default_factory=SimilarityWeights)
    # Years over which era similarity decays (career mid-points this far apart score ~0.37).
    era_decay_years: float = 10.0
    # League tier -> multiplier for how much time in that league counts towards similarity.
    league_tier_weights: dict[int, float] = Field(default_factory=lambda: {1: 1.0, 2: 0.6, 3: 0.35})
    unknown_tier_weight: float = 0.5
    # Loan spells count for less than permanent spells.
    loan_weight: float = 0.6


class DifficultyBand(BaseModel):
    """A player is eligible for a difficulty when ALL constraints hold.

    Popularity is measured over the pool of possible daily answers. A large pool uses the
    popularity *rank* (1 = most Wikipedia editions), so Easy stays "the ~200 most famous
    footballers" however many obscure players are imported. A small pool (fewer than
    ``DailyConfig.rank_bands_min_pool`` players, e.g. a fresh development database) uses the
    percentiles instead, because absolute ranks would leave some bands empty.
    """

    min_popularity_percentile: float = 0.0
    max_popularity_percentile: float = 1.0
    min_popularity_rank: int | None = None  # None = no constraint
    max_popularity_rank: int | None = None
    min_profile_completeness: float = 0.5
    min_career_end_year: int | None = None  # None = no constraint; active players count as current year


class DailyConfig(BaseModel):
    timezone: str = "UTC"
    max_attempts: dict[str, int] = Field(default_factory=lambda: {"easy": 25, "normal": 20, "hard": 15})
    difficulty_multiplier: dict[str, float] = Field(default_factory=lambda: {"easy": 1.0, "normal": 1.5, "hard": 2.0})
    base_score: int = 1000
    score_penalty_per_extra_guess: int = 40
    min_win_score: int = 100
    recent_answer_exclusion_days: int = 90
    # Bands switch from percentiles to ranks once the daily-answer pool has this many players.
    rank_bands_min_pool: int = 1000
    bands: dict[str, DifficultyBand] = Field(
        default_factory=lambda: {
            "easy": DifficultyBand(min_popularity_percentile=0.85, max_popularity_rank=200,
                                   min_profile_completeness=0.7, min_career_end_year=1995),
            # Normal starts at rank 1 so that legends who retired before 1995 (not Easy) can be answers.
            "normal": DifficultyBand(min_popularity_percentile=0.55, max_popularity_percentile=0.97,
                                     max_popularity_rank=800, min_profile_completeness=0.6),
            "hard": DifficultyBand(min_popularity_percentile=0.10, max_popularity_percentile=0.80,
                                   min_popularity_rank=200, max_popularity_rank=3000,
                                   min_profile_completeness=0.55),
        }
    )
    # Which per-attribute hints are shown at each difficulty.
    hint_detail: dict[str, Literal["full", "partial", "minimal"]] = Field(
        default_factory=lambda: {"easy": "full", "normal": "partial", "hard": "minimal"}
    )


class MultiplayerConfig(BaseModel):
    min_players: int = 2
    max_players: int = 5
    selection_timeout_seconds: int = 120
    turn_timeout_seconds: int = 90
    answer_timeout_seconds: int = 60
    max_questions_per_player: int = 20
    max_final_guesses: int = 3
    max_consecutive_timeouts: int = 3
    max_rounds: int = 40
    # Whether participants other than the guesser may see a selection (the guesser never can).
    reveal_selection_to_others: bool = True
    room_idle_ttl_minutes: int = 60
    base_score: int = 1000
    question_penalty: int = 30
    wrong_guess_penalty: int = 100
    min_solve_score: int = 100
    solve_order_bonus: list[int] = Field(default_factory=lambda: [300, 200, 100])


class MatchmakingConfig(BaseModel):
    min_players: int = 2
    max_players: int = 5
    # Form a smaller match once the oldest ticket has waited this long.
    partial_match_after_seconds: int = 15
    ticket_ttl_seconds: int = 300
    poll_interval_seconds: float = 1.0


class GameConfig(BaseModel):
    similarity: SimilarityConfig = Field(default_factory=SimilarityConfig)
    daily: DailyConfig = Field(default_factory=DailyConfig)
    multiplayer: MultiplayerConfig = Field(default_factory=MultiplayerConfig)
    matchmaking: MatchmakingConfig = Field(default_factory=MatchmakingConfig)

    @model_validator(mode="after")
    def _check(self) -> GameConfig:
        mp = self.multiplayer
        if not 2 <= mp.min_players <= mp.max_players <= 5:
            raise ValueError("multiplayer player limits must satisfy 2 <= min <= max <= 5")
        mm = self.matchmaking
        if not 2 <= mm.min_players <= mm.max_players <= mp.max_players:
            raise ValueError("matchmaking limits must fit inside the multiplayer limits")
        return self


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def build_game_config(override_json: str | None) -> GameConfig:
    defaults = GameConfig().model_dump()
    if override_json:
        defaults = _deep_merge(defaults, json.loads(override_json))
    return GameConfig.model_validate(defaults)


@lru_cache
def get_game_config() -> GameConfig:
    return build_game_config(get_settings().game_config_json)
