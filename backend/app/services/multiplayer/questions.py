"""Structured multiplayer questions and their database-backed evaluation.

Rules for answers:

* **Yes** requires a recorded fact (e.g. a club spell, an award row).
* **No** requires the relevant attribute to be *known* and to exclude the asked value
  (e.g. known positions without "goalkeeper"; club history covering most of the career).
* Otherwise the answer is **Unknown**. Missing data is never treated as a negative fact,
  and an LLM is never consulted.

Question text is rendered on the server from the template and a validated parameter, so
structured questions cannot carry arbitrary text.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationFailed
from app.services.football.facts import PlayerFacts
from app.services.football.text import normalize_name

Answer = Literal["yes", "no", "unknown"]
ParamType = Literal["country", "continent", "confederation", "club", "league", "trophy", "position", "category",
                    "year", "decade", "height", "caps"]

# A "No" about club/league history requires the recorded spells to cover this much of the career.
CLUB_HISTORY_NO_THRESHOLD = 0.8
CATEGORIES = {"goalkeeper": "goalkeeper", "defender": "defender", "midfielder": "midfielder", "forward": "forward"}
CONTINENTS = {"AF": "Africa", "AS": "Asia", "EU": "Europe", "NA": "North America", "SA": "South America",
              "OC": "Oceania"}
CONFEDERATIONS = ("UEFA", "CONMEBOL", "CONCACAF", "CAF", "AFC", "OFC")
HOME_NATIONS = {"england", "scotland", "wales", "northern ireland"}


@dataclass(frozen=True)
class Template:
    code: str
    group: str
    label: str
    text: str
    param: ParamType | None = None


TEMPLATES: dict[str, Template] = {t.code: t for t in [
    Template("nationality_is", "identity", "Nationality", "Is the footballer {value}?", "country"),
    Template("continent_is", "identity", "Continent", "Is the footballer from {value}?", "continent"),
    Template("confederation_is", "identity", "Confederation", "Is the footballer from a {value} nation?",
             "confederation"),
    Template("born_in_country", "identity", "Country of birth", "Was the footballer born in {value}?", "country"),
    Template("born_before", "identity", "Born before", "Was the footballer born before {value}?", "year"),
    Template("born_in_decade", "identity", "Born in decade", "Was the footballer born in the {value}s?", "decade"),
    Template("taller_than", "identity", "Height", "Is the footballer taller than {value} cm?", "height"),
    Template("left_footed", "identity", "Left-footed", "Is the footballer left-footed?"),
    Template("position_category", "position", "Position group", "Is the footballer a {value}?", "category"),
    Template("position_is", "position", "Specific position", "Does the footballer play as a {value}?", "position"),
    Template("played_for_club", "career", "Club", "Has the footballer played for {value}?", "club"),
    Template("played_in_league", "career", "League", "Has the footballer played in the {value}?", "league"),
    Template("played_in_country", "career", "Club football abroad/home",
             "Has the footballer played club football in {value}?", "country"),
    Template("career_in_decade", "career", "Active in decade", "Did the footballer play in the {value}s?", "decade"),
    Template("is_retired", "status", "Retired", "Is the footballer retired?"),
    Template("is_active", "status", "Still playing", "Is the footballer still playing?"),
    Template("is_deceased", "status", "Deceased", "Has the footballer passed away?"),
    Template("senior_international", "international", "International",
             "Has the footballer played for a senior national team?"),
    Template("caps_over", "international", "Caps", "Has the footballer won more than {value} international caps?",
             "caps"),
    Template("won_award", "honours", "Individual award", "Has the footballer won the {value}?", "trophy"),
]}


@dataclass(frozen=True)
class ResolvedParam:
    raw: str | int | None
    label: str | None
    id: uuid.UUID | None = None
    number: int | None = None


async def resolve_param(db: AsyncSession, template: Template, value: Any) -> ResolvedParam:
    """Validate a client-supplied parameter and return a server-side label for the question text."""
    if template.param is None:
        return ResolvedParam(None, None)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValidationFailed("This question needs a value.", code="question_param_required")
    kind = template.param
    if kind in ("year", "decade", "height", "caps"):
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationFailed("Expected a number.", code="question_param_invalid") from exc
        ranges = {"year": (1850, 2030), "decade": (1850, 2030), "height": (140, 220), "caps": (0, 250)}
        low, high = ranges[kind]
        if not low <= number <= high or (kind == "decade" and number % 10):
            raise ValidationFailed("That value is out of range.", code="question_param_invalid")
        return ResolvedParam(value, str(number), number=number)
    if kind == "category":
        if value not in CATEGORIES:
            raise ValidationFailed("Unknown position group.", code="question_param_invalid")
        return ResolvedParam(value, CATEGORIES[value])
    if kind == "continent":
        if value not in CONTINENTS:
            raise ValidationFailed("Unknown continent.", code="question_param_invalid")
        return ResolvedParam(value, CONTINENTS[value])
    if kind == "confederation":
        if value not in CONFEDERATIONS:
            raise ValidationFailed("Unknown confederation.", code="question_param_invalid")
        return ResolvedParam(value, value)
    if kind == "position":
        row = (await db.execute(text("SELECT id, name FROM football.positions WHERE code = :c"),
                                {"c": str(value)})).first()
        if row is None:
            raise ValidationFailed("Unknown position.", code="question_param_invalid")
        return ResolvedParam(value, row.name.lower(), id=row.id)
    try:
        entity_id = uuid.UUID(str(value))
    except ValueError as exc:
        raise ValidationFailed("Invalid selection.", code="question_param_invalid") from exc
    sql = {
        "country": "SELECT id, name, demonym FROM football.countries WHERE id = :id",
        "club": "SELECT id, name, NULL AS demonym FROM football.clubs WHERE id = :id",
        "league": ("SELECT l.id, c.name, NULL AS demonym FROM football.leagues l "
                   "JOIN football.competitions c ON c.id = l.competition_id WHERE l.id = :id"),
        "trophy": "SELECT id, name, NULL AS demonym FROM football.trophies WHERE id = :id",
    }[kind]
    row = (await db.execute(text(sql), {"id": entity_id})).first()
    if row is None:
        raise ValidationFailed("Unknown selection.", code="question_param_invalid")
    label = row.name
    if template.code == "nationality_is":
        label = row.demonym or f"from {row.name}"
    return ResolvedParam(value, label, id=row.id)


def render_question(template: Template, param: ResolvedParam) -> str:
    return template.text.format(value=param.label) if template.param else template.text


def _yes_no(condition: bool) -> Answer:
    return "yes" if condition else "no"


def _decade_overlap(start: int | None, end: int | None, status: str | None, decade: int) -> Answer:
    if start is None:
        return "unknown"
    decade_end = decade + 9
    if end is None and status == "active":
        end = datetime.now(UTC).year
    if end is not None:
        return _yes_no(start <= decade_end and end >= decade)
    if decade <= start <= decade_end:
        return "yes"
    if start > decade_end:
        return "no"
    return "unknown"


def _career_well_covered(facts: PlayerFacts) -> bool:
    senior = [s for s in facts.spells if not s.is_youth]
    return (len(senior) >= 2 and facts.club_history_coverage is not None
            and facts.club_history_coverage >= CLUB_HISTORY_NO_THRESHOLD)


def evaluate(template: Template, param: ResolvedParam, facts: PlayerFacts) -> tuple[Answer, dict]:
    """Answer a structured question from stored facts. Returns (answer, evidence)."""
    code = template.code
    nat_ids = facts.nationality_country_ids

    if code == "nationality_is":
        if param.id in nat_ids or any(t["country_id"] == param.id for t in facts.senior_teams):
            return "yes", {"basis": "nationality"}
        return ("no" if nat_ids else "unknown"), {"basis": "nationality", "known": bool(nat_ids)}

    if code == "continent_is":
        continents = {n["continent"] for n in facts.nationalities if n["continent"]}
        if param.label in continents:
            return "yes", {"basis": "nationality continent"}
        complete = nat_ids and all(n["continent"] for n in facts.nationalities)
        return ("no" if complete else "unknown"), {"basis": "nationality continent"}

    if code == "confederation_is":
        confeds = {n["confederation"] for n in facts.nationalities if n["confederation"]}
        if param.raw in confeds:
            return "yes", {"basis": "nationality confederation"}
        complete = nat_ids and all(n["confederation"] for n in facts.nationalities)
        return ("no" if complete else "unknown"), {"basis": "nationality confederation"}

    if code == "born_in_country":
        if facts.birth_country_id is None:
            return "unknown", {"basis": "birth country unknown"}
        if facts.birth_country_id == param.id:
            return "yes", {"basis": "birth country", "value": facts.birth_country}
        # Birthplaces in the UK are often recorded at UK level: cannot tell which home nation.
        asked = normalize_name(param.label or "")
        if asked in HOME_NATIONS and normalize_name(facts.birth_country or "") == "united kingdom":
            return "unknown", {"basis": "birth country recorded as United Kingdom"}
        return "no", {"basis": "birth country", "value": facts.birth_country}

    if code in ("born_before", "born_in_decade"):
        if facts.birth_year is None:
            return "unknown", {"basis": "birth year unknown"}
        number = param.number or 0
        result = facts.birth_year < number if code == "born_before" else number <= facts.birth_year <= number + 9
        return _yes_no(result), {"basis": "birth year", "value": facts.birth_year}

    if code == "taller_than":
        if facts.height_cm is None:
            return "unknown", {"basis": "height unknown"}
        return _yes_no(facts.height_cm > (param.number or 0)), {"basis": "height", "value": facts.height_cm}

    if code == "left_footed":
        if facts.preferred_foot in (None, "both"):
            return "unknown", {"basis": "preferred foot", "value": facts.preferred_foot}
        return _yes_no(facts.preferred_foot == "left"), {"basis": "preferred foot", "value": facts.preferred_foot}

    if code == "position_category":
        categories = {p["category"] for p in facts.positions}
        if not categories:
            return "unknown", {"basis": "positions unknown"}
        return _yes_no(param.raw in categories), {"basis": "positions", "value": [p["name"] for p in facts.positions]}

    if code == "position_is":
        if not facts.positions:
            return "unknown", {"basis": "positions unknown"}
        codes = {p["code"] for p in facts.positions}
        asked = str(param.raw)
        # Yes if the player has the asked position or a more specific one (LB counts as full-back).
        if asked in codes or any(asked in _ancestors(c) for c in codes):
            return "yes", {"basis": "positions"}
        # If only a more general position is recorded (e.g. just "defender"), we cannot tell.
        generic_only = [c for c in codes if c in _ancestors(asked)]
        specific_same_branch = [c for c in codes if _category(c) == _category(asked) and c not in _ancestors(asked)]
        if generic_only and not specific_same_branch:
            return "unknown", {"basis": "only a general position is recorded"}
        return "no", {"basis": "positions", "value": [p["name"] for p in facts.positions]}

    if code == "played_for_club":
        matches = [s for s in facts.spells if s.club_id == param.id]
        if matches:
            return "yes", {"basis": "club history", "value": [f"{s.club} {s.start_year or ''}" for s in matches]}
        return ("no" if _career_well_covered(facts) else "unknown"), {"basis": "club history coverage",
                                                                      "coverage": facts.club_history_coverage}

    if code == "played_in_league":
        matches = [s for s in facts.spells if param.id in s.league_ids]
        if matches:
            return "yes", {"basis": "club league", "value": [s.club for s in matches]}
        all_have_leagues = all(s.league_ids for s in facts.spells if not s.is_youth)
        complete = _career_well_covered(facts) and all_have_leagues
        return ("no" if complete else "unknown"), {"basis": "league history coverage"}

    if code == "played_in_country":
        matches = [s for s in facts.spells if s.club_country_id == param.id or param.id in s.league_country_ids]
        if matches:
            return "yes", {"basis": "club country", "value": [s.club for s in matches]}
        complete = _career_well_covered(facts) and all(s.club_country_id for s in facts.spells if not s.is_youth)
        return ("no" if complete else "unknown"), {"basis": "club history coverage"}

    if code == "career_in_decade":
        return _decade_overlap(facts.career_start_year, facts.career_end_year, facts.playing_status,
                               param.number or 0), {"basis": "career years"}

    if code == "is_retired":
        if facts.is_deceased:
            return "yes", {"basis": "deceased"}
        if facts.playing_status is None:
            return "unknown", {"basis": "playing status unknown"}
        return _yes_no(facts.playing_status == "retired"), {"basis": "playing status"}

    if code == "is_active":
        if facts.is_deceased:
            return "no", {"basis": "deceased"}
        if facts.playing_status is None:
            return "unknown", {"basis": "playing status unknown"}
        return _yes_no(facts.playing_status == "active"), {"basis": "playing status"}

    if code == "is_deceased":
        if facts.is_deceased:
            return "yes", {"basis": "date of death recorded"}
        if facts.playing_status == "active":
            return "no", {"basis": "currently active"}
        return "unknown", {"basis": "no date of death recorded"}

    if code == "senior_international":
        senior = facts.senior_teams
        if senior:
            return "yes", {"basis": "national team history", "value": [t["name"] for t in senior]}
        return "unknown", {"basis": "no senior national-team record"}

    if code == "caps_over":
        caps = [t["caps"] for t in facts.senior_teams if t["caps"] is not None]
        if not caps:
            return "unknown", {"basis": "caps unknown"}
        return _yes_no(sum(caps) > (param.number or 0)), {"basis": "caps", "value": sum(caps)}

    if code == "won_award":
        matches = [a for a in facts.awards if a["trophy_id"] == param.id]
        if matches:
            return "yes", {"basis": "awards", "value": [a["year"] for a in matches]}
        # The absence of an award record is not evidence that it was never won.
        return "unknown", {"basis": "no award record"}

    raise ValidationFailed("Unknown question type.", code="unknown_template")


_POSITION_PARENT = {"CB": "DF", "SW": "DF", "FB": "DF", "LB": "FB", "RB": "FB", "WB": "FB", "DM": "MF",
                    "CM": "MF", "AM": "MF", "WM": "MF", "W": "FW", "SS": "FW", "CF": "FW"}
_ROOT_CATEGORY = {"GK": "goalkeeper", "DF": "defender", "MF": "midfielder", "FW": "forward"}


def _ancestors(code: str) -> list[str]:
    chain, current = [], code
    while current in _POSITION_PARENT:
        current = _POSITION_PARENT[current]
        chain.append(current)
    return chain


def _category(code: str) -> str | None:
    root = ([code, *_ancestors(code)])[-1]
    return _ROOT_CATEGORY.get(root)


def template_catalogue() -> list[dict]:
    return [{"code": t.code, "group": t.group, "label": t.label, "text": t.text, "param": t.param}
            for t in TEMPLATES.values()]


def static_options() -> dict[str, list[dict]]:
    return {
        "continent": [{"value": k, "label": v} for k, v in CONTINENTS.items()],
        "confederation": [{"value": c, "label": c} for c in CONFEDERATIONS],
        "category": [{"value": k, "label": v.title()} for k, v in CATEGORIES.items()],
        "position": [{"value": code, "label": label} for code, label in (
            ("GK", "Goalkeeper"), ("CB", "Centre-back"), ("FB", "Full-back"), ("LB", "Left-back"),
            ("RB", "Right-back"), ("WB", "Wing-back"), ("DM", "Defensive midfielder"),
            ("CM", "Central midfielder"), ("AM", "Attacking midfielder"), ("WM", "Wide midfielder"),
            ("W", "Winger"), ("SS", "Second striker"), ("CF", "Centre-forward"))],
    }
