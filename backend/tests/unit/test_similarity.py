"""Similarity scoring: explainable components, unknown data excluded, identical = 100."""

from __future__ import annotations

import uuid

from app.core.game_config import SimilarityConfig
from app.services.daily.feedback import era_direction, status_for, temperature
from app.services.football.profiles import PlayerProfile
from app.services.football.similarity import (
    compare,
    era_similarity,
    position_similarity,
    rank_all,
    weighted_jaccard,
)

CONFIG = SimilarityConfig()
EUROPE, SOUTH_AMERICA = uuid.uuid4(), uuid.uuid4()
ENGLAND, ARGENTINA, FRANCE = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
UNITED, MADRID, BARCA = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
PREMIER, LALIGA = uuid.uuid4(), uuid.uuid4()


def profile(name: str, *, nationality=(), continent=(), positions=("CF",), primary="CF", categories=("forward",),
            clubs=None, leagues=None, trophies=(), teams=(), start=2000, end=2015, popularity=0.5) -> PlayerProfile:
    return PlayerProfile(
        id=uuid.uuid4(), name=name, nationality_ids=frozenset(nationality), continent_ids=frozenset(continent),
        position_codes=frozenset(positions), primary_position=primary, position_categories=frozenset(categories),
        club_years=clubs or {}, league_years=leagues or {}, trophy_ids=frozenset(trophies),
        senior_national_team_ids=frozenset(teams), international_caps=None, career_start_year=start,
        career_end_year=end, popularity_percentile=popularity, difficulty_tiers=frozenset(),
    )


BECKHAM = profile("Beckham", nationality=[ENGLAND], continent=[EUROPE], positions=["WM"], primary="WM",
                  categories=["midfielder"], clubs={UNITED: 10.0, MADRID: 4.0}, leagues={PREMIER: 10, LALIGA: 4},
                  start=1993, end=2013)
ROONEY = profile("Rooney", nationality=[ENGLAND], continent=[EUROPE], clubs={UNITED: 13.0}, leagues={PREMIER: 13},
                 start=2002, end=2021)
MESSI = profile("Messi", nationality=[ARGENTINA], continent=[SOUTH_AMERICA], positions=["W", "CF"], primary="W",
                clubs={BARCA: 17.0}, leagues={LALIGA: 17}, start=2004, end=None)


def test_identical_player_scores_100() -> None:
    result = compare(BECKHAM, BECKHAM, CONFIG)
    assert result.score == 100.0


def test_non_identical_never_reaches_100() -> None:
    twin = profile("Twin", nationality=[ENGLAND], continent=[EUROPE], positions=["WM"], primary="WM",
                   categories=["midfielder"], clubs={UNITED: 10.0, MADRID: 4.0}, leagues={PREMIER: 10, LALIGA: 4},
                   start=1993, end=2013)
    assert compare(twin, BECKHAM, CONFIG).score <= 99.9


def test_shared_club_and_nationality_beats_unrelated() -> None:
    assert compare(ROONEY, BECKHAM, CONFIG).score > compare(MESSI, BECKHAM, CONFIG).score


def test_unknown_components_are_excluded_not_penalised() -> None:
    sparse = profile("Sparse", nationality=[ENGLAND], continent=[EUROPE], positions=["WM"], primary="WM",
                     categories=["midfielder"], start=1995, end=2012)
    result = compare(sparse, BECKHAM, CONFIG)
    assert result.components["club_history"].score is None  # no club data -> unknown, not 0
    assert result.components["honours"].score is None
    # Known components all match well, so the renormalised score stays high.
    assert result.score > 80


def test_weighted_jaccard_weights_time_spent() -> None:
    long_spell = weighted_jaccard({UNITED: 10.0}, {UNITED: 10.0, MADRID: 1.0})
    short_spell = weighted_jaccard({MADRID: 1.0}, {UNITED: 10.0, MADRID: 1.0})
    assert long_spell is not None and short_spell is not None
    assert long_spell > short_spell > 0
    assert weighted_jaccard({}, {UNITED: 1.0}) is None


def test_position_similarity_levels() -> None:
    cb = profile("CB", positions=["CB"], primary="CB", categories=["defender"])
    lb = profile("LB", positions=["LB"], primary="LB", categories=["defender"])
    cm = profile("CM", positions=["CM"], primary="CM", categories=["midfielder"])
    gk = profile("GK", positions=["GK"], primary="GK", categories=["goalkeeper"])
    fw = profile("FW", positions=["CF"], primary="CF", categories=["forward"])
    assert position_similarity(cb, cb) == 1.0
    assert position_similarity(cb, lb) == 0.6  # same line
    assert position_similarity(cb, cm) == 0.25  # neighbouring line
    assert position_similarity(gk, fw) == 0.0
    assert position_similarity(profile("none", positions=(), primary=None, categories=()), cb) is None


def test_era_similarity() -> None:
    a = profile("a", start=2000, end=2010)
    b = profile("b", start=2005, end=2015)
    c = profile("c", start=1960, end=1970)
    assert era_similarity(a, a, 10) == 1.0
    assert era_similarity(a, b, 10) > era_similarity(a, c, 10)
    assert era_similarity(profile("x", start=None, end=None), a, 10) is None


def test_rank_all_puts_target_first_and_is_deterministic() -> None:
    pool = {p.id: p for p in (BECKHAM, ROONEY, MESSI)}
    ranks = rank_all(BECKHAM, pool, CONFIG)
    assert ranks[BECKHAM.id] == (1, 100.0)
    assert ranks[ROONEY.id][0] == 2
    assert ranks == rank_all(BECKHAM, pool, CONFIG)


def test_feedback_helpers() -> None:
    assert status_for(None) == "unknown"
    assert status_for(0.2, shared=True) == "close"  # any overlap is never reported as a miss
    assert status_for(0.0, shared=False) == "miss"
    assert status_for(1.0, shared=True) == "match"
    assert temperature(1, 1000) == "correct"
    assert temperature(5, 1000) == "on_fire"
    assert temperature(900, 1000) == "cold"
    assert era_direction(profile("old", start=1980, end=1990), profile("new", start=2010, end=2020)) == "later"
    assert era_direction(profile("new", start=2010, end=2020), profile("old", start=1980, end=1990)) == "earlier"
