"""Role-aware expansion of the entities referenced by staged players.

Starting from players, we follow only the properties each role needs, e.g. a team's
country (P17), league (P118) and class (P31), a league's country, a country's continent.
This keeps the closure small (thousands of items, not millions) and is shared by the
API extractor (to decide what to fetch) and the transform step (to decide what to load).
"""

from __future__ import annotations

from collections import defaultdict

from ingestion.sources.wikidata import parse as wd

PLAYER_REFS = {"P54": "team", "P27": "country", "P1532": "country", "P19": "place", "P413": "position",
               "P166": "award", "P552": "foot"}
PLAYER_QUALIFIER_REFS = {("P54", "P1642"): "transaction"}
ROLE_FOLLOW: dict[str, dict[str, str]] = {
    "team": {"P31": "class", "P17": "country", "P118": "league", "P1532": "country"},
    "place": {"P17": "country"},
    "country": {"P30": "continent"},
    "league": {"P17": "country", "P31": "class"},
    "award": {"P31": "class"},
}


def player_references(entity: dict) -> dict[str, set[str]]:
    refs: dict[str, set[str]] = defaultdict(set)
    for prop, role in PLAYER_REFS.items():
        for qid in wd.item_values(entity, prop):
            refs[qid].add(role)
    for (prop, qualifier), role in PLAYER_QUALIFIER_REFS.items():
        for statement in wd.statements(entity, prop):
            for qid in statement.qualifier_item(qualifier):
                refs[qid].add(role)
    return refs


def follow(entity: dict, roles: set[str]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for role in roles:
        for prop, next_role in ROLE_FOLLOW.get(role, {}).items():
            for qid in wd.item_values(entity, prop):
                out[qid].add(next_role)
    # Birthplaces / P17 targets that are themselves countries need their continent.
    if wd.first_string(entity, "P297"):
        for qid in wd.item_values(entity, "P30"):
            out[qid].add("continent")
    return out


MAX_DEPTH = 4
