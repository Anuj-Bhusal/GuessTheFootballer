"""Explainable football-profile similarity used by Daily Contexto.

Each attribute yields a score in [0, 1] or ``None`` when either player lacks the data.
Unknown attributes are excluded and the remaining weights renormalised, so missing data
neither helps nor hurts a guess. Weights come from ``GameConfig.similarity``.

Multi-valued career attributes use a *weighted* Jaccard over years spent (scaled by league
tier and loan status), so a decade at a club counts far more than a six-month loan.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass

from app.core.game_config import SimilarityConfig
from app.services.football.profiles import PlayerProfile

CATEGORY_ORDER = {"goalkeeper": 0, "defender": 1, "midfielder": 2, "forward": 3}
GENERIC_CODES = {"DF", "MF", "FW", "FB"}


@dataclass(frozen=True)
class ComponentScore:
    name: str
    score: float | None
    weight: float


@dataclass(frozen=True)
class SimilarityResult:
    score: float  # 0..100
    components: dict[str, ComponentScore]


def overlap_coefficient(a: frozenset, b: frozenset) -> float | None:
    if not a or not b:
        return None
    return len(a & b) / min(len(a), len(b))


def weighted_jaccard(a: dict[uuid.UUID, float], b: dict[uuid.UUID, float]) -> float | None:
    if not a or not b:
        return None
    keys = a.keys() | b.keys()
    numerator = sum(min(a.get(k, 0.0), b.get(k, 0.0)) for k in keys)
    denominator = sum(max(a.get(k, 0.0), b.get(k, 0.0)) for k in keys)
    if denominator <= 0:
        return None
    # sqrt softens the score: sharing one long spell should register clearly.
    return math.sqrt(numerator / denominator)


def position_similarity(a: PlayerProfile, b: PlayerProfile) -> float | None:
    if not a.position_codes or not b.position_codes:
        return None
    if a.primary_position and a.primary_position == b.primary_position:
        return 1.0
    specific_a = a.position_codes - GENERIC_CODES
    specific_b = b.position_codes - GENERIC_CODES
    if specific_a & specific_b:
        return 0.85
    if a.position_categories & b.position_categories:
        return 0.6
    if not a.position_categories or not b.position_categories:
        return None
    distance = min(abs(CATEGORY_ORDER[x] - CATEGORY_ORDER[y])
                   for x in a.position_categories for y in b.position_categories)
    return 0.25 if distance == 1 else 0.0


def _career_bounds(p: PlayerProfile) -> tuple[int, int] | None:
    if p.career_start_year is None:
        return None
    end = p.career_end_year if p.career_end_year is not None else p.career_start_year + 8
    return p.career_start_year, max(end, p.career_start_year)


def era_similarity(a: PlayerProfile, b: PlayerProfile, decay_years: float) -> float | None:
    bounds_a, bounds_b = _career_bounds(a), _career_bounds(b)
    if bounds_a is None or bounds_b is None:
        return None
    overlap = min(bounds_a[1], bounds_b[1]) - max(bounds_a[0], bounds_b[0]) + 1
    shortest = min(bounds_a[1] - bounds_a[0] + 1, bounds_b[1] - bounds_b[0] + 1)
    overlap_ratio = max(overlap, 0) / shortest
    mid_a = (bounds_a[0] + bounds_a[1]) / 2
    mid_b = (bounds_b[0] + bounds_b[1]) / 2
    decay = math.exp(-abs(mid_a - mid_b) / decay_years)
    return max(overlap_ratio, decay)


def international_similarity(a: PlayerProfile, b: PlayerProfile) -> float | None:
    if not a.senior_national_team_ids or not b.senior_national_team_ids:
        return None  # an empty list means "no data", not "never capped"
    if a.senior_national_team_ids & b.senior_national_team_ids:
        return 1.0
    return 0.35


def honours_similarity(a: PlayerProfile, b: PlayerProfile) -> float | None:
    if not a.trophy_ids or not b.trophy_ids:
        return None
    return math.sqrt(len(a.trophy_ids & b.trophy_ids) / len(a.trophy_ids | b.trophy_ids))


def compare(guess: PlayerProfile, target: PlayerProfile, config: SimilarityConfig) -> SimilarityResult:
    weights = config.weights
    if guess.id == target.id:
        components = {name: ComponentScore(name, 1.0, w) for name, w in weights.model_dump().items()}
        return SimilarityResult(100.0, components)
    raw = {
        "position": position_similarity(guess, target),
        "nationality": overlap_coefficient(guess.nationality_ids, target.nationality_ids),
        "continent": overlap_coefficient(guess.continent_ids, target.continent_ids),
        "league_history": weighted_jaccard(guess.league_years, target.league_years),
        "club_history": weighted_jaccard(guess.club_years, target.club_years),
        "era": era_similarity(guess, target, config.era_decay_years),
        "international": international_similarity(guess, target),
        "honours": honours_similarity(guess, target),
    }
    components = {name: ComponentScore(name, score, getattr(weights, name)) for name, score in raw.items()}
    known = [c for c in components.values() if c.score is not None and c.weight > 0]
    total_weight = sum(c.weight for c in known)
    if total_weight <= 0:
        return SimilarityResult(0.0, components)
    score = sum(c.weight * (c.score or 0.0) for c in known) / total_weight
    # A non-identical player can never reach 100.
    return SimilarityResult(round(min(score * 100, 99.9), 1), components)


def rank_all(target: PlayerProfile, pool: dict[uuid.UUID, PlayerProfile],
             config: SimilarityConfig) -> dict[uuid.UUID, tuple[int, float]]:
    """Rank every pool member by similarity to ``target`` (rank 1 = the target itself)."""
    scored = [(compare(p, target, config).score, p.popularity_percentile, pid) for pid, p in pool.items()]
    scored.sort(key=lambda t: (-t[0], -t[1], str(t[2])))
    return {pid: (index + 1, score) for index, (score, _, pid) in enumerate(scored)}
