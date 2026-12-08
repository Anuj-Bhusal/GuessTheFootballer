"""reference data: continents, confederations, positions, data sources, achievements

Structural lookup data only. No footballer records are seeded here: players come
exclusively from the ingestion pipeline.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08
"""
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NS = uuid.UUID("6f1b8d8e-4a51-4f7e-9d3c-2a9f6f1e0b10")


def _id(kind: str, code: str) -> uuid.UUID:
    """Stable ids so later migrations and fixtures can reference seed rows."""
    return uuid.uuid5(_NS, f"{kind}:{code}")


CONTINENTS = [
    ("AF", "Africa"), ("AS", "Asia"), ("EU", "Europe"), ("NA", "North America"),
    ("SA", "South America"), ("OC", "Oceania"), ("AN", "Antarctica"),
]

CONFEDERATIONS = [
    ("UEFA", "Union of European Football Associations", "EU"),
    ("CONMEBOL", "South American Football Confederation", "SA"),
    ("CONCACAF", "Confederation of North, Central America and Caribbean Association Football", "NA"),
    ("CAF", "Confederation of African Football", "AF"),
    ("AFC", "Asian Football Confederation", "AS"),
    ("OFC", "Oceania Football Confederation", "OC"),
]

# (code, name, category, parent_code, is_generic, sort_order)
POSITIONS = [
    ("GK", "Goalkeeper", "goalkeeper", None, False, 10),
    ("DF", "Defender", "defender", None, True, 20),
    ("CB", "Centre-back", "defender", "DF", False, 21),
    ("SW", "Sweeper", "defender", "DF", False, 22),
    ("FB", "Full-back", "defender", "DF", True, 23),
    ("LB", "Left-back", "defender", "FB", False, 24),
    ("RB", "Right-back", "defender", "FB", False, 25),
    ("WB", "Wing-back", "defender", "FB", False, 26),
    ("MF", "Midfielder", "midfielder", None, True, 30),
    ("DM", "Defensive midfielder", "midfielder", "MF", False, 31),
    ("CM", "Central midfielder", "midfielder", "MF", False, 32),
    ("AM", "Attacking midfielder", "midfielder", "MF", False, 33),
    ("WM", "Wide midfielder", "midfielder", "MF", False, 34),
    ("FW", "Forward", "forward", None, True, 40),
    ("W", "Winger", "forward", "FW", False, 41),
    ("SS", "Second striker", "forward", "FW", False, 42),
    ("CF", "Centre-forward", "forward", "FW", False, 43),
]

DATA_SOURCES = [
    ("wikidata", "Wikidata", "https://www.wikidata.org", "CC0 1.0",
     "Structured data from Wikidata, available under CC0."),
    ("wikipedia", "Wikipedia", "https://en.wikipedia.org", "CC BY-SA 4.0",
     "Text from Wikipedia, available under the Creative Commons Attribution-ShareAlike License 4.0."),
    ("system", "Derived data", None, None, "Values computed by Guess the Footballer from other sources."),
]

ACHIEVEMENTS = [
    ("first_daily_win", "Kick-off", "Win your first Daily Contexto challenge.", "spark", 10),
    ("daily_sniper", "Sniper", "Win a Daily Contexto challenge in 3 guesses or fewer.", "target", 20),
    ("daily_hard_win", "Deep Cut", "Win a Hard Daily Contexto challenge.", "flame", 30),
    ("daily_streak_3", "Hat-trick", "Win the daily challenge 3 days in a row.", "streak", 40),
    ("daily_streak_7", "Week of Form", "Win the daily challenge 7 days in a row.", "streak", 50),
    ("daily_streak_30", "Season Ticket", "Win the daily challenge 30 days in a row.", "crown", 60),
    ("mp_first_game", "Squad Player", "Complete a multiplayer game.", "users", 70),
    ("mp_first_win", "Match Winner", "Win a multiplayer game.", "trophy", 80),
    ("mp_mind_reader", "Mind Reader", "Identify your footballer after 5 or fewer questions.", "brain", 90),
    ("mp_wins_10", "Seasoned Pro", "Win 10 multiplayer games.", "medal", 100),
]


def upgrade() -> None:
    continents = sa.table("continents", sa.column("id", sa.UUID), sa.column("code"), sa.column("name"),
                          schema="football")
    op.bulk_insert(continents, [{"id": _id("continent", c), "code": c, "name": n} for c, n in CONTINENTS])

    confederations = sa.table("confederations", sa.column("id", sa.UUID), sa.column("code"), sa.column("name"),
                              sa.column("continent_id", sa.UUID), schema="football")
    op.bulk_insert(confederations, [
        {"id": _id("confederation", c), "code": c, "name": n, "continent_id": _id("continent", cont)}
        for c, n, cont in CONFEDERATIONS
    ])

    positions = sa.table("positions", sa.column("id", sa.UUID), sa.column("code"), sa.column("name"),
                         sa.column("category"), sa.column("parent_id", sa.UUID), sa.column("is_generic"),
                         sa.column("sort_order"), schema="football")
    op.bulk_insert(positions, [
        {"id": _id("position", code), "code": code, "name": name, "category": cat,
         "parent_id": _id("position", parent) if parent else None, "is_generic": generic, "sort_order": order}
        for code, name, cat, parent, generic, order in POSITIONS
    ])

    sources = sa.table("data_sources", sa.column("id", sa.UUID), sa.column("code"), sa.column("name"),
                       sa.column("url"), sa.column("license"), sa.column("attribution"), schema="football")
    op.bulk_insert(sources, [
        {"id": _id("source", code), "code": code, "name": name, "url": url, "license": lic, "attribution": attr}
        for code, name, url, lic, attr in DATA_SOURCES
    ])

    achievements = sa.table("achievements", sa.column("id", sa.UUID), sa.column("code"), sa.column("name"),
                            sa.column("description"), sa.column("icon"), sa.column("sort_order"), schema="game")
    op.bulk_insert(achievements, [
        {"id": _id("achievement", code), "code": code, "name": name, "description": desc, "icon": icon,
         "sort_order": order}
        for code, name, desc, icon, order in ACHIEVEMENTS
    ])


def downgrade() -> None:
    op.execute("DELETE FROM game.achievements")
    op.execute("DELETE FROM football.data_sources WHERE code IN ('wikidata', 'wikipedia', 'system')")
    op.execute("UPDATE football.positions SET parent_id = NULL")
    op.execute("DELETE FROM football.positions")
    op.execute("DELETE FROM football.confederations")
    op.execute("DELETE FROM football.continents")
