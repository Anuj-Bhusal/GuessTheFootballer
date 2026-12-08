"""Which footballers are discovered, which teams count as football clubs, and position mapping.

These pin down the fixes for well-known players going missing: fixed quotas crowding them
out, non-footballers (actors, writers, NFL players) taking places, other sports' teams
being stored as clubs, and the one-word "centerhalf" position being unmapped.
"""

from __future__ import annotations

from typing import Any

from ingestion.sources.wikidata.discovery import (
    CONTINENTS,
    DiscoveryProfile,
    default_profiles,
    discover,
    threshold_profiles,
)
from ingestion.transformers import mappings as mp
from ingestion.transformers.wikidata import WikidataTransformer
from tests.unit.test_ingestion_transform import ITEMS, claim, entity, item, player_entity, when


# ---------------------------------------------------------------- positions
def test_centerhalf_is_a_midfielder_and_goaltender_stays_unmapped() -> None:
    assert mp.map_position("centerhalf") == "MF"  # Wikidata's Q1109563, e.g. on Pedri
    assert mp.map_position("centre half") == "CB"  # the two-word British term is unchanged
    assert mp.map_position("goaltender") is None  # the ice hockey position: never guessed
    assert mp.map_position("goalkeeper") == "GK"


# ---------------------------------------------------------------- team sport filter
def test_other_sports_teams_are_not_football_clubs() -> None:
    # Label evidence.
    assert mp.is_other_sport_team("Toronto Maple Leafs ice hockey club", [], [])
    assert mp.is_other_sport_team("Arcadia national basketball team", [], [])
    # Sport (P641) evidence: American football, Canadian football, ice hockey.
    assert mp.is_other_sport_team("Buffalo Bills", ["American football team"], ["Q41323"])
    assert mp.is_other_sport_team("BC Lions", [], ["Q248534"])
    assert mp.is_other_sport_team("HC Dynamo Moscow", [], ["Q41466"])
    # Class (P31) evidence alone.
    assert mp.is_other_sport_team("Some Tigers", ["American football team"], [])


def test_football_clubs_are_kept_even_with_odd_tags() -> None:
    assert not mp.is_other_sport_team("Manchester United F.C.", ["association football club"], ["Q2736"])
    assert not mp.is_other_sport_team("Athens Kallithea F.C.", [], ["Q31930761"])  # men's association football
    assert not mp.is_other_sport_team("Nissan FC Ladies", [], ["Q606060"])
    # A multi-sport club tagged with one other sport but named as a football club is kept.
    assert not mp.is_other_sport_team("FC Sportul Studențesc București", [], ["Q5372"])
    assert not mp.is_other_sport_team("Genoa C.F.C.", [], ["Q5375"])
    # Generic or missing tags: kept (dropping a real club would delete a fact).
    assert not mp.is_other_sport_team("East Bengal Club", [], ["Q216048"])
    assert not mp.is_other_sport_team("Stallions", [], [])
    # A football class wins over a sport tag.
    assert not mp.is_other_sport_team("Real Example", ["association football club"], ["Q5372"])
    # Words for other sports in a football club's name: Catalan "d'Esports", the town of Rugby.
    assert not mp.is_other_sport_team("Centre d'Esports Sabadell Futbol Club", ["association football club"],
                                      ["Q2736"])
    assert not mp.is_other_sport_team("Rugby Town F.C.", ["association football club"], ["Q2736"])
    assert mp.is_other_sport_team("Team Example eSports", [], [])
    # Futsal and beach soccer teams are skipped even when wrongly tagged as association football.
    assert mp.is_other_sport_team("Arcadia national futsal team", [], ["Q2736"])
    assert mp.is_other_sport_team("Arcadia national beach soccer team", ["association football club"], [])


def test_transformer_drops_spells_at_other_sports_teams() -> None:
    items = {
        **ITEMS,
        "Q90080": entity("Q90080", "Arcadia Bisons", {"P641": [claim(item("Q41323"))]}),  # American football
        "Q90081": entity("Q90081", "Arcadia Icemen", {"P641": [claim(item("Q41466"))]}),  # ice hockey
    }
    spells = [
        claim(item("Q90020"), sid="s1", qualifiers={"P580": [when(2009, precision=9)]}),
        claim(item("Q90080"), sid="s2", qualifiers={"P580": [when(2001, precision=9)]}),
        claim(item("Q90081"), sid="s3"),
    ]
    result = WikidataTransformer({"Q91000": player_entity(spells=spells)}, items, current_year=2026).run()
    assert [s.club_qid for s in result.players["Q91000"].spells] == ["Q90020"]
    assert "Q90080" not in result.clubs and "Q90081" not in result.clubs
    assert {("Q90080", "non_football_team"), ("Q90081", "non_football_team")} <= {
        (i.record_ref, i.code) for i in result.issues}


# ---------------------------------------------------------------- discovery
def test_every_discovery_query_requires_a_team() -> None:
    for profile in [*threshold_profiles(30, 10000), *default_profiles(1000)]:
        query = profile.query()
        assert "?item wdt:P106 wd:Q937857" in query
        assert "FILTER EXISTS { ?item wdt:P54 ?team . }" in query
    assert "P54" not in DiscoveryProfile("x", 10, require_team=False).query()


def test_threshold_profiles_take_everyone_above_the_bar() -> None:
    profiles = {p.name: p for p in threshold_profiles(30, 10000)}
    assert profiles["global"].min_sitelinks == 30 and profiles["global"].limit == 10000
    # Extras reach lower for women and under-represented regions, but stay bounded.
    assert profiles["women"].female_only and profiles["women"].min_sitelinks == 15
    assert profiles["women"].limit == 400
    for name in ("africa", "asia", "south_america", "north_america", "oceania"):
        assert profiles[name].continent_qid == CONTINENTS[name]
        assert profiles[name].min_sitelinks == 20 and profiles[name].limit == 200
    assert "FILTER(?links >= 30)" in profiles["global"].query()


class _FakeClient:
    """Answers discovery SPARQL from an in-memory table, honouring the profile filters."""

    def __init__(self, rows: list[tuple[str, int, bool, str | None]]) -> None:
        self.rows = rows  # (qid, sitelinks, female, continent qid)
        self.queries: list[str] = []

    async def sparql(self, query: str, *, discovery: bool = False) -> list[dict[str, Any]]:
        self.queries.append(query)
        floor = int(query.split("FILTER(?links >= ")[1].split(")")[0])
        limit = int(query.rsplit("LIMIT ", 1)[1])
        female = "wdt:P21" in query
        continent = query.split("wdt:P30 wd:")[1].split(" ")[0] if "wdt:P30" in query else None
        hits = [r for r in self.rows
                if r[1] >= floor and (not female or r[2]) and (continent is None or r[3] == continent)]
        hits.sort(key=lambda r: r[1], reverse=True)
        return [{"item": {"value": f"http://www.wikidata.org/entity/{q}"}, "links": {"value": str(n)}}
                for q, n, _, _ in hits[:limit]]


async def test_threshold_discovery_is_not_crowded_out_by_quotas() -> None:
    # 60 European men at 40-99 sitelinks, two Argentine goalkeepers at 45 and 49 (the reported
    # Armani/Rulli case), a woman at 16 and an African player at 22.
    rows: list[tuple[str, int, bool, str | None]] = [(f"Q{1000 + i}", 40 + i, False, CONTINENTS["europe"])
                                                     for i in range(60)]
    rows += [("Q5484508", 45, False, CONTINENTS["south_america"]), ("Q5879014", 49, False, CONTINENTS["south_america"])]
    rows += [("Q7000", 16, True, CONTINENTS["europe"]), ("Q8000", 22, False, CONTINENTS["africa"])]
    rows += [("Q9000", 12, False, CONTINENTS["europe"])]  # below every bar

    found = dict(await discover(_FakeClient(rows), threshold_profiles(30, 10000), 10000))
    assert {"Q5484508", "Q5879014", "Q7000", "Q8000"} <= set(found)
    assert all(f"Q{1000 + i}" in found for i in range(60))
    assert "Q9000" not in found

    # The quota strategy at a small size keeps only the very top of the global list.
    quota = dict(await discover(_FakeClient(rows), default_profiles(20), 20))
    assert len(quota) == 20 and "Q5484508" not in quota
