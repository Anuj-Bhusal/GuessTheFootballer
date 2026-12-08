"""Duplicate player detection and conservative auto-merging.

* Exact duplicates (same normalised name, same full date of birth, at least one shared club)
  are merged automatically: the less-linked record points at the survivor via ``merged_into_id``
  and drops out of the game pool.
* Near duplicates (very similar names, same birth year) are only *flagged* in
  ``player_merge_candidates`` for human review. Similar names alone are common in football
  (e.g. several "Ronaldo"s), so they are never merged automatically.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class ResolutionStats:
    merged: int = 0
    flagged: int = 0


async def resolve_duplicates(db: AsyncSession, *, near_threshold: float = 0.85) -> ResolutionStats:
    stats = ResolutionStats()
    exact = (await db.execute(text(
        """
        SELECT a.id AS a_id, b.id AS b_id,
               COALESCE(a.sitelinks_count, 0) AS a_links, COALESCE(b.sitelinks_count, 0) AS b_links,
               (SELECT count(*) FROM football.player_club_history ha
                  JOIN football.player_club_history hb ON hb.club_id = ha.club_id AND hb.player_id = b.id
                 WHERE ha.player_id = a.id) AS shared_clubs
        FROM football.players a
        JOIN football.players b
          ON a.normalized_name = b.normalized_name AND a.date_of_birth = b.date_of_birth AND a.id < b.id
        WHERE a.merged_into_id IS NULL AND b.merged_into_id IS NULL AND a.birth_date_precision = 'day'
        """
    ))).all()
    for row in exact:
        winner, loser = (row.a_id, row.b_id) if row.a_links >= row.b_links else (row.b_id, row.a_id)
        first, second = sorted([row.a_id, row.b_id])
        if row.shared_clubs > 0:
            await db.execute(text("UPDATE football.players SET merged_into_id = :w, is_game_eligible = false "
                                  "WHERE id = :l"), {"w": winner, "l": loser})
            status, reason, score = "merged", "same name, date of birth and shared club", 1.0
            stats.merged += 1
        else:
            status, reason, score = "pending", "same name and date of birth, no shared club", 0.9
            stats.flagged += 1
        await db.execute(text(
            "INSERT INTO football.player_merge_candidates (player_a_id, player_b_id, score, reason, status) "
            "VALUES (:a, :b, :s, :r, :st) ON CONFLICT (player_a_id, player_b_id) DO NOTHING"),
            {"a": first, "b": second, "s": score, "r": reason, "st": status})

    await db.execute(text("SELECT set_config('pg_trgm.similarity_threshold', :t, true)"),
                     {"t": str(near_threshold)})
    near = (await db.execute(text(
        """
        SELECT a.id AS a_id, b.id AS b_id, similarity(a.normalized_name, b.normalized_name) AS sim
        FROM football.players a
        JOIN football.players b
          ON a.normalized_name % b.normalized_name AND a.birth_year = b.birth_year AND a.id < b.id
        WHERE a.merged_into_id IS NULL AND b.merged_into_id IS NULL
          AND a.normalized_name <> b.normalized_name
        """
    ))).all()
    for row in near:
        result = await db.execute(text(
            "INSERT INTO football.player_merge_candidates (player_a_id, player_b_id, score, reason, status) "
            "VALUES (:a, :b, :s, 'similar name and same birth year', 'pending') "
            "ON CONFLICT (player_a_id, player_b_id) DO NOTHING"),
            {"a": row.a_id, "b": row.b_id, "s": float(row.sim)})
        stats.flagged += result.rowcount or 0
    await db.commit()
    return stats
