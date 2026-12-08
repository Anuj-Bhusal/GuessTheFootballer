"""Footballer name search for guess inputs and multiplayer selection.

This is *not* a catalogue: callers must be authenticated and in a game context, queries
need at least 2 characters, results are capped, and endpoints are rate limited. Results
carry only disambiguation details (birth year, nationality, position).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.services.football.text import normalize_name, sql_like_escape

MIN_QUERY_LENGTH = 2
MAX_RESULTS = 10


@dataclass(frozen=True)
class PlayerSuggestion:
    id: uuid.UUID
    name: str
    birth_year: int | None
    nationality: str | None
    position: str | None
    matched_alias: str | None = None


_SEARCH_SQL = text(
    r"""
    WITH matches AS (
        SELECT a.player_id,
               max(word_similarity(:q, a.normalized_alias)) AS wsim,
               max(similarity(:q, a.normalized_alias)) AS sim,
               bool_or(a.normalized_alias = :q) AS exact_hit,
               bool_or(a.normalized_alias LIKE :prefix ESCAPE '\'
                       OR a.normalized_alias LIKE :word_prefix ESCAPE '\') AS prefix_hit,
               (array_agg(a.alias ORDER BY word_similarity(:q, a.normalized_alias) DESC))[1] AS best_alias
        FROM football.player_aliases a
        JOIN football.players p ON p.id = a.player_id
        WHERE p.is_game_eligible
          AND (a.normalized_alias LIKE :prefix ESCAPE '\'
               OR a.normalized_alias LIKE :word_prefix ESCAPE '\'
               OR :q <% a.normalized_alias)
        GROUP BY a.player_id
    )
    SELECT p.id, coalesce(p.known_as, p.full_name) AS name, p.birth_year, m.best_alias,
           m.exact_hit, m.prefix_hit, m.wsim, m.sim,
           (SELECT c.name FROM football.player_nationalities n
              JOIN football.countries c ON c.id = n.country_id
             WHERE n.player_id = p.id ORDER BY (n.nationality_type = 'sporting') DESC, c.name LIMIT 1) AS nationality,
           (SELECT pos.name FROM football.player_positions pp
              JOIN football.positions pos ON pos.id = pp.position_id
             WHERE pp.player_id = p.id ORDER BY pp.is_primary DESC, pos.sort_order LIMIT 1) AS position
    FROM matches m JOIN football.players p ON p.id = m.player_id
    ORDER BY m.exact_hit DESC, m.prefix_hit DESC, m.wsim DESC, p.popularity_score DESC
    LIMIT :limit
    """
)


async def search_players(db: AsyncSession, query: str, limit: int = 8) -> list[PlayerSuggestion]:
    normalized = normalize_name(query)
    if len(normalized) < MIN_QUERY_LENGTH:
        return []
    limit = max(1, min(limit, MAX_RESULTS))
    escaped = sql_like_escape(normalized)
    # Lower word-similarity threshold for typo tolerance ("mesii", "ronaldihno").
    await db.execute(text("SELECT set_config('pg_trgm.word_similarity_threshold', '0.45', true)"))
    rows = await db.execute(_SEARCH_SQL, {"q": normalized, "prefix": f"{escaped}%", "word_prefix": f"% {escaped}%",
                                          "limit": limit})
    return [PlayerSuggestion(id=r.id, name=r.name, birth_year=r.birth_year, nationality=r.nationality,
                             position=r.position, matched_alias=r.best_alias if r.best_alias != r.name else None)
            for r in rows]


async def ensure_eligible(db: AsyncSession, player_id: uuid.UUID) -> PlayerSuggestion:
    rows = await db.execute(text(
        """
        SELECT p.id, coalesce(p.known_as, p.full_name) AS name, p.birth_year,
               (SELECT c.name FROM football.player_nationalities n JOIN football.countries c ON c.id = n.country_id
                 WHERE n.player_id = p.id ORDER BY (n.nationality_type = 'sporting') DESC, c.name LIMIT 1)
                 AS nationality,
               (SELECT pos.name FROM football.player_positions pp JOIN football.positions pos
                  ON pos.id = pp.position_id WHERE pp.player_id = p.id
                 ORDER BY pp.is_primary DESC, pos.sort_order LIMIT 1) AS position
        FROM football.players p WHERE p.id = :id AND p.is_game_eligible
        """), {"id": player_id})
    row = rows.first()
    if row is None:
        raise NotFound("That footballer is not available in this game.", code="player_not_available")
    return PlayerSuggestion(id=row.id, name=row.name, birth_year=row.birth_year, nationality=row.nationality,
                            position=row.position)


def _as_suggestion_dicts(suggestions: list[PlayerSuggestion]) -> list[dict]:
    return [{"id": str(s.id), "name": s.name, "birth_year": s.birth_year, "nationality": s.nationality,
             "position": s.position} for s in suggestions]


async def resolve_guess(db: AsyncSession, *, player_id: uuid.UUID | None, name: str | None) -> PlayerSuggestion:
    """Resolve a guess given either an id (from autocomplete) or free text (typo tolerant)."""
    if player_id is not None:
        return await ensure_eligible(db, player_id)
    if not name or len(normalize_name(name)) < MIN_QUERY_LENGTH:
        raise ValidationFailed("Enter a footballer's name.", code="name_required")
    candidates = await search_players(db, name, limit=5)
    if not candidates:
        raise NotFound("No footballer matches that name.", code="player_not_found")
    normalized = normalize_name(name)
    exact = [c for c in candidates if normalize_name(c.name) == normalized
             or (c.matched_alias and normalize_name(c.matched_alias) == normalized)]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise _ambiguous(exact)
    # No exact match: accept the best fuzzy match only if it is confident and unrivalled.
    top = candidates[0]
    rival = len(candidates) > 1 and await _is_confident(db, normalized, candidates[1].id)
    if await _is_confident(db, normalized, top.id) and not rival:
        return top
    raise _ambiguous(candidates)


async def _is_confident(db: AsyncSession, normalized: str, player_id: uuid.UUID) -> bool:
    row = await db.execute(text(
        "SELECT max(word_similarity(:q, normalized_alias)) FROM football.player_aliases WHERE player_id = :id"),
        {"q": normalized, "id": player_id})
    return (row.scalar() or 0) >= 0.75


def _ambiguous(candidates: list[PlayerSuggestion]) -> Conflict:
    return Conflict("Several footballers match that name. Pick one from the list.", code="ambiguous_player",
                    details={"candidates": _as_suggestion_dicts(candidates)})
