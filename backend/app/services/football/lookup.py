"""Name lookup for question parameters (countries, clubs, leagues, individual awards).

Used only by participants of a running game to fill in a structured question. These are
reference entities, not footballers, so nothing here can reveal a hidden selection.
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.football.text import normalize_name, sql_like_escape

LookupKind = Literal["country", "club", "league", "trophy"]

_SQL: dict[str, str] = {
    "country": r"""
        SELECT id, name, NULL AS detail FROM football.countries
        WHERE lower(name) LIKE :prefix ESCAPE '\' OR lower(name) LIKE :word ESCAPE '\'
              OR lower(coalesce(demonym, '')) LIKE :prefix ESCAPE '\'
        ORDER BY (lower(name) LIKE :prefix ESCAPE '\') DESC, name LIMIT :limit
    """,
    "club": r"""
        SELECT c.id, c.name, co.name AS detail FROM football.clubs c
        LEFT JOIN football.countries co ON co.id = c.country_id
        WHERE c.normalized_name LIKE :prefix ESCAPE '\' OR c.normalized_name LIKE :word ESCAPE '\'
              OR :q <% c.normalized_name
        ORDER BY (c.normalized_name LIKE :prefix ESCAPE '\') DESC, word_similarity(:q, c.normalized_name) DESC,
                 c.name
        LIMIT :limit
    """,
    "league": r"""
        SELECT l.id, comp.name, co.name AS detail FROM football.leagues l
        JOIN football.competitions comp ON comp.id = l.competition_id
        LEFT JOIN football.countries co ON co.id = l.country_id
        WHERE lower(comp.name) LIKE :prefix ESCAPE '\' OR lower(comp.name) LIKE :word ESCAPE '\'
              OR lower(coalesce(co.name, '')) LIKE :prefix ESCAPE '\'
        ORDER BY l.tier NULLS LAST, comp.name LIMIT :limit
    """,
    "trophy": r"""
        SELECT id, name, NULL AS detail FROM football.trophies
        WHERE trophy_type = 'individual_award'
          AND (normalized_name LIKE :prefix ESCAPE '\' OR normalized_name LIKE :word ESCAPE '\'
               OR :q <% normalized_name)
        ORDER BY prestige DESC, name LIMIT :limit
    """,
}


async def lookup(db: AsyncSession, kind: LookupKind, query: str, limit: int = 10) -> list[dict]:
    normalized = normalize_name(query)
    if len(normalized) < 2:
        return []
    escaped = sql_like_escape(normalized)
    rows = await db.execute(text(_SQL[kind]), {"q": normalized, "prefix": f"{escaped}%", "word": f"% {escaped}%",
                                               "limit": max(1, min(limit, 20))})
    return [{"value": str(r.id), "label": r.name, "detail": r.detail} for r in rows]
