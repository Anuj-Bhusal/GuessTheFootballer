"""The selector -> target assignment must be a derangement: complete, one-to-one, no self-assignment."""

from __future__ import annotations

import itertools
import random
from collections import Counter

import pytest

from app.services.multiplayer.derangement import is_valid_derangement, random_derangement


@pytest.mark.parametrize("size", [2, 3, 4, 5])
def test_always_valid(size: int) -> None:
    players = [f"p{i}" for i in range(size)]
    for _ in range(2000):
        mapping = random_derangement(players)
        assert is_valid_derangement(mapping, players)
        assert all(selector != target for selector, target in mapping.items())
        assert sorted(mapping.values()) == sorted(players)  # everyone is guessed exactly once


def test_two_players_swap() -> None:
    assert random_derangement(["alice", "bob"]) == {"alice": "bob", "bob": "alice"}


def test_five_players_each_selects_for_one_other() -> None:
    players = ["a", "b", "c", "d", "e"]
    mapping = random_derangement(players)
    assert len(mapping) == 5
    assert set(mapping) == set(players)
    assert len(set(mapping.values())) == 5
    assert not any(k == v for k, v in mapping.items())


@pytest.mark.parametrize("size,count", [(3, 2), (4, 9), (5, 44)])
def test_uniform_over_all_derangements(size: int, count: int) -> None:
    """Rejection sampling is uniform: every derangement appears with similar frequency."""
    players = list(range(size))
    expected = [p for p in itertools.permutations(players) if all(a != b for a, b in zip(players, p, strict=True))]
    assert len(expected) == count
    rng = random.Random(1234)
    draws = 300 * count
    seen: Counter[tuple[int, ...]] = Counter()
    for _ in range(draws):
        mapping = random_derangement(players, rng)
        seen[tuple(mapping[p] for p in players)] += 1
    assert set(seen) == set(expected)
    for frequency in seen.values():
        assert abs(frequency - 300) < 300 * 0.35


def test_fallback_is_still_a_derangement() -> None:
    """If rejection sampling never succeeds (rigged RNG), Sattolo's algorithm is used."""

    class IdentityShuffle(random.Random):
        def shuffle(self, x) -> None:  # leaves the list unchanged: every candidate is rejected
            return None

    players = ["a", "b", "c", "d", "e"]
    mapping = random_derangement(players, IdentityShuffle(7))
    assert is_valid_derangement(mapping, players)


@pytest.mark.parametrize("players", [[], ["solo"], ["a", "a", "b"]])
def test_rejects_invalid_input(players: list[str]) -> None:
    with pytest.raises(ValueError):
        random_derangement(players)


def test_validator_detects_bad_mappings() -> None:
    players = ["a", "b", "c"]
    assert not is_valid_derangement({"a": "a", "b": "c", "c": "b"}, players)  # self-assignment
    assert not is_valid_derangement({"a": "b", "b": "a"}, players)  # c omitted
    assert not is_valid_derangement({"a": "b", "b": "b", "c": "a"}, players)  # b guessed twice
