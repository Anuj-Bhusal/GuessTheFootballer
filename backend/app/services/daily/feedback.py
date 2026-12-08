"""Explainable, difficulty-dependent feedback for a Daily Contexto guess.

Detail levels (``DailyConfig.hint_detail``):

* ``minimal`` (hard): similarity score, rank and temperature only.
* ``partial`` (normal): plus a status per attribute (match / close / miss / unknown) and
  whether the hidden footballer's career was earlier or later.
* ``full`` (easy): plus the shared values by name (clubs, leagues, nationalities, awards).

Feedback describes the relationship between the guess and the hidden footballer; it never
contains the hidden footballer's name or id. "unknown" means one side lacks data, which
is shown as such and is never presented as a mismatch.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.football.profiles import PlayerProfile
from app.services.football.similarity import SimilarityResult

ATTRIBUTE_LABELS = {
    "position": "Position",
    "nationality": "Nationality",
    "continent": "Continent",
    "league_history": "Leagues",
    "club_history": "Clubs",
    "era": "Era",
    "international": "National team",
    "honours": "Honours",
}

_MISS_TEXT = {
    "position": "Plays in a different area of the pitch",
    "nationality": "Different nationality",
    "continent": "From a different continent",
    "league_history": "No league in common",
    "club_history": "No club in common",
    "era": "A different era",
    "international": "Represented a different national team",
    "honours": "No major award in common",
}

_MAX_NAMES = 3


def status_for(score: float | None, shared: bool | None = None) -> str:
    """Status of one attribute.

    ``shared`` (for set-valued attributes) says whether anything is in common, so a small
    overlap such as one short spell at the same club is reported as "close", never "miss".
    """
    if score is None:
        return "unknown"
    if shared is not None:
        if not shared:
            return "miss"
        return "match" if score >= 0.95 else "close"
    if score >= 0.95:
        return "match"
    if score >= 0.5:
        return "close"
    return "miss"


def _shared(guess: PlayerProfile, target: PlayerProfile) -> dict[str, bool]:
    return {
        "nationality": bool(guess.nationality_ids & target.nationality_ids),
        "continent": bool(guess.continent_ids & target.continent_ids),
        "league_history": bool(guess.league_years.keys() & target.league_years.keys()),
        "club_history": bool(guess.club_years.keys() & target.club_years.keys()),
        "international": bool(guess.senior_national_team_ids & target.senior_national_team_ids),
        "honours": bool(guess.trophy_ids & target.trophy_ids),
    }


def temperature(rank: int, pool_size: int) -> str:
    if rank == 1:
        return "correct"
    if rank <= 10:
        return "on_fire"
    if rank <= max(50, int(pool_size * 0.03)):
        return "hot"
    if rank <= max(150, int(pool_size * 0.15)):
        return "warm"
    if rank <= pool_size * 0.5:
        return "cool"
    return "cold"


def era_direction(guess: PlayerProfile, target: PlayerProfile) -> str | None:
    def middle(p: PlayerProfile) -> float | None:
        if p.career_start_year is None:
            return None
        end = p.career_end_year if p.career_end_year is not None else p.career_start_year + 8
        return (p.career_start_year + end) / 2

    a, b = middle(guess), middle(target)
    if a is None or b is None:
        return None
    if abs(a - b) <= 2:
        return "same"
    return "later" if b > a else "earlier"


def _position_text(score: float | None) -> str | None:
    if score is None:
        return None
    if score >= 1.0:
        return "Same main position"
    if score >= 0.85:
        return "Shares a position"
    if score >= 0.6:
        return "Same area of the pitch"
    if score >= 0.25:
        return "Neighbouring line on the pitch"
    return _MISS_TEXT["position"]


async def _names(db: AsyncSession, sql: str, ids: set[uuid.UUID]) -> list[str]:
    if not ids:
        return []
    rows = await db.execute(text(sql), {"ids": list(ids)})
    return [r[0] for r in rows][:_MAX_NAMES]


async def shared_names(db: AsyncSession, guess: PlayerProfile, target: PlayerProfile) -> dict[str, list[str]]:
    return {
        "club_history": await _names(
            db, "SELECT name FROM football.clubs WHERE id = ANY(:ids) ORDER BY name",
            set(guess.club_years.keys() & target.club_years.keys())),
        "league_history": await _names(
            db, "SELECT c.name FROM football.leagues l JOIN football.competitions c ON c.id = l.competition_id "
                "WHERE l.id = ANY(:ids) ORDER BY l.tier NULLS LAST, c.name",
            set(guess.league_years.keys() & target.league_years.keys())),
        "nationality": await _names(
            db, "SELECT name FROM football.countries WHERE id = ANY(:ids) ORDER BY name",
            set(guess.nationality_ids & target.nationality_ids)),
        "honours": await _names(
            db, "SELECT name FROM football.trophies WHERE id = ANY(:ids) ORDER BY prestige DESC, name",
            set(guess.trophy_ids & target.trophy_ids)),
    }


async def build_feedback(db: AsyncSession, *, result: SimilarityResult, guess: PlayerProfile,
                         target: PlayerProfile, rank: int, pool_size: int, detail: str) -> dict[str, Any]:
    feedback: dict[str, Any] = {"temperature": temperature(rank, pool_size), "detail": detail}
    if detail == "minimal" or guess.id == target.id:
        feedback["attributes"] = []
        return feedback
    names = await shared_names(db, guess, target) if detail == "full" else {}
    shared = _shared(guess, target)
    attributes = []
    for key, component in result.components.items():
        if component.weight <= 0:
            continue
        status = status_for(component.score, shared.get(key))
        item: dict[str, Any] = {"key": key, "label": ATTRIBUTE_LABELS[key], "status": status, "hint": None}
        if key == "position":
            item["hint"] = _position_text(component.score)
        elif key == "era":
            direction = era_direction(guess, target)
            item["direction"] = direction
            item["hint"] = {"same": "Played in the same era",
                            "later": "The hidden footballer's career came later",
                            "earlier": "The hidden footballer's career came earlier"}.get(direction or "")
        elif status in ("match", "close") and names.get(key):
            item["hint"] = "Shared: " + ", ".join(names[key])
        elif status in ("match", "close"):
            item["hint"] = {"nationality": "Shares a nationality", "continent": "Same continent",
                            "league_history": "Played in the same league(s)",
                            "club_history": "Played for the same club(s)",
                            "international": "Same national team",
                            "honours": "Won the same award(s)"}.get(key)
        elif status == "miss":
            item["hint"] = _MISS_TEXT[key]
        else:
            item["hint"] = "Not enough data to compare"
        attributes.append(item)
    feedback["attributes"] = attributes
    return feedback
