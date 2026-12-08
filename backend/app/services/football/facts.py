"""Structured facts about one footballer, loaded from the normalised tables.

Used by the multiplayer question evaluator and to build the private fact sheet shown to
the player who selected the footballer. Never sent to the player who must guess it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound


@dataclass
class ClubSpellFact:
    club_id: uuid.UUID
    club: str
    club_country_id: uuid.UUID | None
    start_year: int | None
    end_year: int | None
    is_loan: bool
    is_youth: bool
    league_ids: list[uuid.UUID] = field(default_factory=list)
    league_names: list[str] = field(default_factory=list)
    league_country_ids: list[uuid.UUID] = field(default_factory=list)


@dataclass
class PlayerFacts:
    id: uuid.UUID
    name: str
    full_name: str
    description: str | None
    biography: str | None
    gender: str | None
    birth_date: str | None
    birth_year: int | None
    birth_place: str | None
    birth_country_id: uuid.UUID | None
    birth_country: str | None
    is_deceased: bool | None
    death_year: int | None
    height_cm: int | None
    preferred_foot: str | None
    playing_status: str | None
    career_start_year: int | None
    career_end_year: int | None
    club_history_coverage: float | None
    nationalities: list[dict] = field(default_factory=list)  # {country_id, name, demonym, type, continent_id, ...}
    positions: list[dict] = field(default_factory=list)  # {code, name, category, primary}
    spells: list[ClubSpellFact] = field(default_factory=list)
    national_teams: list[dict] = field(default_factory=list)  # {id, name, country_id, level, caps, goals, years}
    awards: list[dict] = field(default_factory=list)  # {trophy_id, name, year}

    @property
    def nationality_country_ids(self) -> set[uuid.UUID]:
        return {n["country_id"] for n in self.nationalities}

    @property
    def senior_teams(self) -> list[dict]:
        return [t for t in self.national_teams if t["level"] == "senior"]


async def load_facts(db: AsyncSession, player_id: uuid.UUID) -> PlayerFacts:
    p = (await db.execute(text(
        """
        SELECT p.id, coalesce(p.known_as, p.full_name) AS name, p.full_name, p.description, p.biography, p.gender,
               p.date_of_birth, p.birth_date_precision, p.birth_year, p.birth_place, p.birth_country_id,
               bc.name AS birth_country, p.is_deceased, p.death_year, p.height_cm, p.preferred_foot,
               p.playing_status, coalesce(p.career_start_year, f.career_start_year) AS career_start_year,
               p.career_end_year, f.club_history_coverage
        FROM football.players p
        LEFT JOIN football.countries bc ON bc.id = p.birth_country_id
        LEFT JOIN football.player_features f ON f.player_id = p.id
        WHERE p.id = :id
        """), {"id": player_id})).first()
    if p is None:
        raise NotFound("Footballer not found.")
    birth_date = None
    if p.date_of_birth is not None:
        birth_date = (p.date_of_birth.isoformat() if p.birth_date_precision == "day"
                      else p.date_of_birth.strftime("%Y-%m"))
    facts = PlayerFacts(
        id=p.id, name=p.name, full_name=p.full_name, description=p.description, biography=p.biography,
        gender=p.gender, birth_date=birth_date, birth_year=p.birth_year, birth_place=p.birth_place,
        birth_country_id=p.birth_country_id, birth_country=p.birth_country, is_deceased=p.is_deceased,
        death_year=p.death_year, height_cm=p.height_cm, preferred_foot=p.preferred_foot,
        playing_status=p.playing_status, career_start_year=p.career_start_year, career_end_year=p.career_end_year,
        club_history_coverage=p.club_history_coverage,
    )
    for r in await db.execute(text(
        """
        SELECT n.country_id, c.name, c.demonym, n.nationality_type, c.continent_id, ct.name AS continent,
               c.confederation_id, cf.code AS confederation
        FROM football.player_nationalities n
        JOIN football.countries c ON c.id = n.country_id
        LEFT JOIN football.continents ct ON ct.id = c.continent_id
        LEFT JOIN football.confederations cf ON cf.id = c.confederation_id
        WHERE n.player_id = :id ORDER BY (n.nationality_type = 'sporting') DESC, c.name
        """), {"id": player_id}):
        facts.nationalities.append({"country_id": r.country_id, "name": r.name, "demonym": r.demonym,
                                    "type": r.nationality_type, "continent_id": r.continent_id,
                                    "continent": r.continent, "confederation_id": r.confederation_id,
                                    "confederation": r.confederation})
    for r in await db.execute(text(
        """
        SELECT pos.code, pos.name, pos.category, pp.is_primary FROM football.player_positions pp
        JOIN football.positions pos ON pos.id = pp.position_id WHERE pp.player_id = :id
        ORDER BY pp.is_primary DESC, pos.sort_order
        """), {"id": player_id}):
        facts.positions.append({"code": r.code, "name": r.name, "category": r.category, "primary": r.is_primary})
    for r in await db.execute(text(
        """
        SELECT h.club_id, c.name AS club, c.country_id AS club_country_id, h.start_year, h.end_year, h.is_loan,
               h.is_youth,
               coalesce(array_agg(l.id) FILTER (WHERE l.id IS NOT NULL), '{}') AS league_ids,
               coalesce(array_agg(comp.name) FILTER (WHERE l.id IS NOT NULL), '{}') AS league_names,
               coalesce(array_agg(l.country_id) FILTER (WHERE l.country_id IS NOT NULL), '{}') AS league_countries
        FROM football.player_club_history h
        JOIN football.clubs c ON c.id = h.club_id
        LEFT JOIN football.club_leagues cl ON cl.club_id = h.club_id
             AND (cl.start_year IS NULL OR h.end_year IS NULL OR cl.start_year <= h.end_year)
             AND (cl.end_year IS NULL OR h.start_year IS NULL OR cl.end_year >= h.start_year)
        LEFT JOIN football.leagues l ON l.id = cl.league_id
        LEFT JOIN football.competitions comp ON comp.id = l.competition_id
        WHERE h.player_id = :id
        GROUP BY h.id, c.name, c.country_id
        ORDER BY h.start_year NULLS LAST, h.end_year NULLS LAST
        """), {"id": player_id}):
        facts.spells.append(ClubSpellFact(
            club_id=r.club_id, club=r.club, club_country_id=r.club_country_id, start_year=r.start_year,
            end_year=r.end_year, is_loan=r.is_loan, is_youth=r.is_youth, league_ids=list(r.league_ids),
            league_names=list(dict.fromkeys(r.league_names)), league_country_ids=list(r.league_countries)))
    for r in await db.execute(text(
        """
        SELECT nt.id, nt.name, nt.country_id, nt.team_level, t.caps, t.goals, t.start_year, t.end_year
        FROM football.player_national_teams t JOIN football.national_teams nt ON nt.id = t.national_team_id
        WHERE t.player_id = :id ORDER BY (nt.team_level = 'senior') DESC, t.start_year NULLS LAST
        """), {"id": player_id}):
        facts.national_teams.append({"id": r.id, "name": r.name, "country_id": r.country_id, "level": r.team_level,
                                     "caps": r.caps, "goals": r.goals, "start_year": r.start_year,
                                     "end_year": r.end_year})
    for r in await db.execute(text(
        """
        SELECT t.id, t.name, pt.year FROM football.player_trophies pt JOIN football.trophies t ON t.id = pt.trophy_id
        WHERE pt.player_id = :id ORDER BY t.prestige DESC, pt.year NULLS LAST
        """), {"id": player_id}):
        facts.awards.append({"trophy_id": r.id, "name": r.name, "year": r.year})
    return facts


def fact_sheet(facts: PlayerFacts) -> dict:
    """Serializable summary for the selector (and for reveals after a game ends)."""
    def years(start: int | None, end: int | None) -> str:
        if start and end:
            return f"{start}–{end}" if start != end else str(start)
        if start:
            return f"{start}–"
        return f"–{end}" if end else "dates unknown"

    return {
        "id": str(facts.id),
        "name": facts.name,
        "full_name": facts.full_name if facts.full_name != facts.name else None,
        "description": facts.description,
        "biography": facts.biography,
        "born": facts.birth_date or (str(facts.birth_year) if facts.birth_year else None),
        "birth_place": ", ".join(x for x in (facts.birth_place, facts.birth_country) if x) or None,
        "deceased": facts.is_deceased,
        "playing_status": facts.playing_status,
        "height_cm": facts.height_cm,
        "preferred_foot": facts.preferred_foot,
        "nationalities": list(dict.fromkeys(n["name"] for n in facts.nationalities)),
        "positions": [p["name"] for p in facts.positions],
        "clubs": [{"club": s.club, "years": years(s.start_year, s.end_year), "loan": s.is_loan,
                   "youth": s.is_youth, "leagues": s.league_names} for s in facts.spells],
        "national_teams": [{"team": t["name"], "caps": t["caps"], "goals": t["goals"],
                            "years": years(t["start_year"], t["end_year"])} for t in facts.national_teams],
        "awards": [f"{a['name']} ({a['year']})" if a["year"] else a["name"] for a in facts.awards],
        "source_note": "Facts from Wikidata (CC0); biography from Wikipedia (CC BY-SA 4.0).",
    }
