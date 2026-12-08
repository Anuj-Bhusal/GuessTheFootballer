"""Who can be guessed, who can be a daily answer, and how difficulty bands are assigned.

A well-documented footballer with no recorded position must still be guessable (it used
to be hidden entirely), while a celebrity whose only football fact is one club must not.
Daily answers need a position and a substantial career. Large pools use popularity ranks
so Easy stays "the most famous" however many players are imported.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_config import DifficultyBand, GameConfig
from app.models import Club, DailyChallenge, Player, PlayerFeatures
from app.services.football.features_builder import rebuild_features
from ingestion.pipeline import prune_orphan_clubs
from tests.factories import FootballWorld


async def _world(db: AsyncSession) -> FootballWorld:
    w = FootballWorld(db)
    await w.country("Arcadia", "AC", "EU", "Arcadian")
    await w.country("Borduria", "BD", "SA", "Bordurian")
    await w.league("Arcadian League", "Arcadia")
    for name in ("Alpha FC", "Beta FC", "Gamma FC"):
        await w.club(name, "Arcadia", "Arcadian League")
    return w


async def _features(db: AsyncSession, name: str, w: FootballWorld) -> tuple[Player, PlayerFeatures]:
    player = await db.get(Player, w.players[name].id, populate_existing=True)
    features = (await db.execute(select(PlayerFeatures).where(PlayerFeatures.player_id == player.id)
                                 .execution_options(populate_existing=True))).scalar_one()
    return player, features


async def test_guessable_and_answerable_are_separate(db: AsyncSession, make_user) -> None:
    w = await _world(db)
    # Many clubs and a national team, but Wikidata records no position (the Mkhitaryan case).
    await w.player("Positionless Star", nationality="Borduria", positions=[], caps=90, sitelinks=150,
                   spells=[("Alpha FC", 2009, 2013), ("Beta FC", 2013, 2016), ("Gamma FC", 2016, 2022)])
    # An actor whose only football fact is one amateur club: not a footballer for the game.
    await w.player("Famous Actor", nationality="Arcadia", positions=[], caps=None, sitelinks=180,
                   spells=[("Alpha FC", 1990, 1991)])
    # A goalkeeper with a single club and no caps: guessable, but too thin for a daily answer.
    await w.player("One Club Keeper", nationality="Arcadia", positions=["GK"], caps=None, sitelinks=60,
                   spells=[("Beta FC", 2000, 2004)])
    # Proper careers: one-club international, and two clubs without caps.
    await w.player("Club Legend", nationality="Arcadia", positions=["CB"], caps=80, sitelinks=120,
                   spells=[("Alpha FC", 1998, 2015)])
    await w.player("Journeyman", nationality="Borduria", positions=["CM"], caps=None, sitelinks=70,
                   spells=[("Beta FC", 2005, 2010), ("Gamma FC", 2010, 2014)])
    await w.finish()

    expected = {  # name: (guessable, answerable)
        "Positionless Star": (True, False),
        "Famous Actor": (False, False),
        "One Club Keeper": (True, False),
        "Club Legend": (True, True),
        "Journeyman": (True, True),
    }
    for name, (guessable, answerable) in expected.items():
        player, features = await _features(db, name, w)
        assert player.is_game_eligible is guessable, name
        # Only possible daily answers are ranked, and only they can be in a difficulty band.
        assert ("popularity_rank" in features.extra) is answerable, name
        if not answerable:
            assert features.difficulty_tiers == [], name
    assert (await _features(db, "Club Legend", w))[1].difficulty_tiers

    # Search follows guessability: the positionless star is found, the actor is not.
    user = await make_user("eli")
    assert [r["name"] for r in (await user.get("/api/v1/daily/search", params={"q": "positionless"})).json()] \
        == ["Positionless Star"]
    assert (await user.get("/api/v1/daily/search", params={"q": "famous actor"})).json() == []


async def test_daily_answers_never_lack_a_position(db: AsyncSession, make_user) -> None:
    w = await _world(db)
    await w.player("Positionless Star", nationality="Borduria", positions=[], caps=90, sitelinks=150,
                   spells=[("Alpha FC", 2009, 2013), ("Beta FC", 2013, 2016)])
    await w.player("Club Legend", nationality="Arcadia", positions=["CB"], caps=80, sitelinks=120,
                   spells=[("Alpha FC", 1998, 2015)])
    await w.finish()
    user = await make_user("ivy")
    assert (await user.get("/api/v1/daily")).status_code == 200
    answers = set((await db.execute(select(DailyChallenge.player_id))).scalars())
    assert answers and w.players["Positionless Star"].id not in answers


async def test_large_pools_use_popularity_ranks(db: AsyncSession) -> None:
    w = await _world(db)
    for i in range(10):  # sitelinks 200, 190, ..., 110: rank i + 1
        await w.player(f"Player {i + 1:02d}", nationality="Arcadia", positions=["CF"], caps=10,
                       sitelinks=200 - 10 * i, spells=[("Alpha FC", 2010, 2020)], playing_status="active")
    await w.finish()

    config = GameConfig()
    config.daily.rank_bands_min_pool = 5
    config.daily.bands = {
        "easy": DifficultyBand(max_popularity_rank=3, min_profile_completeness=0.0),
        "normal": DifficultyBand(min_popularity_rank=2, max_popularity_rank=6, min_profile_completeness=0.0),
        "hard": DifficultyBand(min_popularity_rank=5, min_profile_completeness=0.0),
    }
    stats = await rebuild_features(db, config=config, current_year=2026)
    assert stats.rank_bands and stats.answerable == 10
    tiers = {}
    for i in range(10):
        _, features = await _features(db, f"Player {i + 1:02d}", w)
        tiers[i + 1] = set(features.difficulty_tiers)
        assert features.extra["popularity_rank"] == i + 1
    assert [r for r, t in tiers.items() if "easy" in t] == [1, 2, 3]
    assert [r for r, t in tiers.items() if "normal" in t] == [2, 3, 4, 5, 6]
    assert [r for r, t in tiers.items() if "hard" in t] == [5, 6, 7, 8, 9, 10]
    assert stats.tiers == {"easy": 3, "normal": 5, "hard": 6}

    # Below the pool threshold the percentile bounds apply instead (rank bounds are ignored).
    config.daily.rank_bands_min_pool = 11
    config.daily.bands["easy"] = DifficultyBand(min_popularity_percentile=0.85, max_popularity_rank=1,
                                                min_profile_completeness=0.0)
    stats = await rebuild_features(db, config=config, current_year=2026)
    assert not stats.rank_bands
    easy = [i + 1 for i in range(10)
            if "easy" in (await _features(db, f"Player {i + 1:02d}", w))[1].difficulty_tiers]
    assert easy == [1, 2]  # top 15% by percentile, not just rank 1


async def test_orphan_clubs_are_pruned(db: AsyncSession) -> None:
    w = await _world(db)
    await w.club("Arcadia Bisons", "Arcadia")  # e.g. an American football team stored by older rules
    await w.player("Club Legend", nationality="Arcadia", positions=["CB"], spells=[("Alpha FC", 1998, 2015)])
    await w.finish()
    assert await prune_orphan_clubs(db) == 3  # Beta FC, Gamma FC and the Bisons have no spells
    assert set((await db.execute(select(Club.name))).scalars()) == {"Alpha FC"}
