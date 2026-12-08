from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.game_config import build_game_config


def test_defaults_are_valid() -> None:
    config = build_game_config(None)
    assert config.multiplayer.min_players == 2
    assert config.multiplayer.max_players == 5
    assert config.daily.max_attempts == {"easy": 25, "normal": 20, "hard": 15}


def test_override_merges_nested_keys() -> None:
    config = build_game_config('{"similarity": {"weights": {"club_history": 0.5}}, "daily": {"base_score": 2000}}')
    assert config.similarity.weights.club_history == 0.5
    assert config.similarity.weights.nationality == 0.15  # untouched sibling keeps its default
    assert config.daily.base_score == 2000


@pytest.mark.parametrize("override", [
    '{"multiplayer": {"max_players": 6}}',
    '{"multiplayer": {"min_players": 1}}',
    '{"similarity": {"weights": {"position": -1}}}',
    '{"matchmaking": {"max_players": 5}, "multiplayer": {"max_players": 4}}',
])
def test_invalid_overrides_rejected(override: str) -> None:
    with pytest.raises(ValidationError):
        build_game_config(override)
