"""Random derangement: who selects the footballer that each player must guess.

``random_derangement(players)`` returns ``{selector: target}`` such that

* every player selects for exactly one target and is the target of exactly one selector,
* nobody is their own target (no fixed points), and
* nobody is omitted.

Uniform over all derangements via rejection sampling (expected ~e = 2.72 shuffles), using a
cryptographically secure RNG so assignments cannot be predicted. For two players the only
derangement is the swap. Sattolo's algorithm (always a single cycle, always valid) is a
deterministic-termination fallback that is practically never reached.
"""

from __future__ import annotations

import secrets
from collections.abc import Hashable, Sequence
from random import Random

_MAX_ATTEMPTS = 200


def random_derangement[T: Hashable](players: Sequence[T], rng: Random | None = None) -> dict[T, T]:
    items = list(players)
    if len(items) < 2:
        raise ValueError("a derangement needs at least two players")
    if len(set(items)) != len(items):
        raise ValueError("players must be unique")
    rng = rng or secrets.SystemRandom()
    if len(items) == 2:
        return {items[0]: items[1], items[1]: items[0]}
    for _ in range(_MAX_ATTEMPTS):
        shuffled = items[:]
        rng.shuffle(shuffled)
        if all(a != b for a, b in zip(items, shuffled, strict=True)):
            return dict(zip(items, shuffled, strict=True))
    shuffled = items[:]
    for i in range(len(shuffled) - 1, 0, -1):  # Sattolo: j < i guarantees a single n-cycle
        j = rng.randrange(i)
        shuffled[i], shuffled[j] = shuffled[j], shuffled[i]
    return dict(zip(items, shuffled, strict=True))


def is_valid_derangement[T: Hashable](mapping: dict[T, T], players: Sequence[T]) -> bool:
    people = set(players)
    return (
        set(mapping) == people
        and set(mapping.values()) == people
        and len(set(mapping.values())) == len(mapping)
        and all(selector != target for selector, target in mapping.items())
    )
