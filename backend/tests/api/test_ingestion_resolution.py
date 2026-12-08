"""Duplicate player detection against the real database (pg_trgm similarity included)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Player, PlayerMergeCandidate
from ingestion.resolution import resolve_duplicates
from tests.factories import FootballWorld


async def _world(db: AsyncSession) -> FootballWorld:
    w = FootballWorld(db)
    await w.country("Arcadia", "AC", "EU", "Arcadian")
    await w.league("Arcadian League", "Arcadia")
    await w.club("Arcadia City", "Arcadia", "Arcadian League")
    await w.club("Port Arcadia", "Arcadia", "Arcadian League")
    return w


async def _born(w: FootballWorld, name: str, day: date, *, club: str, sitelinks: int = 10,
                precision: str = "day") -> Player:
    player = await w.player(name, nationality="Arcadia", birth_year=day.year, sitelinks=sitelinks,
                            spells=[(club, day.year + 18, day.year + 25)])
    player.date_of_birth = day
    player.birth_date_precision = precision
    return player


async def test_exact_duplicates_merge_only_with_a_shared_club(db: AsyncSession) -> None:
    w = await _world(db)
    keep = await _born(w, "Juan Perez", date(1991, 4, 2), club="Arcadia City", sitelinks=30)
    dupe = await _born(w, "Juan Perez", date(1991, 4, 2), club="Arcadia City", sitelinks=3)
    # Same name and birthday but no club in common: two different people until a human says otherwise.
    other_a = await _born(w, "Carlos Diaz", date(1993, 8, 9), club="Arcadia City")
    other_b = await _born(w, "Carlos Diaz", date(1993, 8, 9), club="Port Arcadia")
    # Same name, different birthday: never touched.
    await _born(w, "Pedro Alves", date(1990, 1, 1), club="Arcadia City")
    await _born(w, "Pedro Alves", date(1995, 6, 6), club="Arcadia City")
    await db.commit()

    stats = await resolve_duplicates(db)

    await db.refresh(keep)
    await db.refresh(dupe)
    assert dupe.merged_into_id == keep.id and dupe.is_game_eligible is False  # the better-linked record survives
    assert keep.merged_into_id is None
    candidates = {(c.player_a_id, c.player_b_id): c for c in (await db.execute(select(PlayerMergeCandidate))).scalars()}
    merged = candidates[tuple(sorted([keep.id, dupe.id]))]
    assert merged.status == "merged"
    pending = candidates[tuple(sorted([other_a.id, other_b.id]))]
    assert pending.status == "pending"
    for player in (other_a, other_b):
        await db.refresh(player)
        assert player.merged_into_id is None
    assert stats.merged == 1
    assert len(candidates) == 2  # the two "Pedro Alves" were not paired


async def test_similar_names_are_flagged_never_merged(db: AsyncSession) -> None:
    w = await _world(db)
    # Trigram similarity 0.86 (≥ the default 0.85) and the same birth year → flagged for review.
    a = await _born(w, "Maximilian Schwarzenberger", date(1988, 3, 3), club="Arcadia City")
    b = await _born(w, "Maximilian Schwarzenberg", date(1988, 11, 20), club="Arcadia City")
    # Same similar name but another birth year → not a candidate.
    c = await _born(w, "Maximilian Schwarzenberg", date(2001, 3, 3), club="Port Arcadia")
    # Same birth year but only 0.75 similar → below the threshold, not a candidate.
    d = await _born(w, "Jonathan Smithson", date(1994, 3, 3), club="Arcadia City")
    e = await _born(w, "Jonathon Smithson", date(1994, 9, 9), club="Arcadia City")
    await db.commit()

    stats = await resolve_duplicates(db)

    rows = (await db.execute(select(PlayerMergeCandidate))).scalars().all()
    assert [(r.player_a_id, r.player_b_id, r.status) for r in rows] == [(*sorted([a.id, b.id]), "pending")]
    assert rows[0].reason == "similar name and same birth year"
    assert stats.merged == 0 and stats.flagged == 1
    for player in (a, b, c, d, e):
        await db.refresh(player)
        assert player.merged_into_id is None

    # Running resolution again is idempotent.
    again = await resolve_duplicates(db)
    assert again.merged == 0 and again.flagged == 0
