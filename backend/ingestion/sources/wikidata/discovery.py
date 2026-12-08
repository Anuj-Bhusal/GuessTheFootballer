"""Discovering which footballers to import.

A handful of SPARQL queries (not thousands) return candidate QIDs ranked by the number of
Wikipedia language editions (sitelinks), a robust recognisability signal.

Two strategies:

* **Threshold** (``threshold_profiles``, the default): every footballer with at least
  ``min_sitelinks`` sitelinks, so nobody above the bar is crowded out by a fixed quota,
  plus smaller extra profiles that reach a little lower for women and for players from
  Africa, Asia, the Americas and Oceania.
* **Quota** (``default_profiles``): a fixed number of players split between profiles.
  Kept for small development imports (``--limit 300``).

Every query requires a team membership (P54): people whose only link to football is an
occupation statement (actors, writers, politicians who once played) are not candidates.
"""

from __future__ import annotations

from dataclasses import dataclass

from ingestion.sources.wikidata.client import WikidataClient

FOOTBALLER = "Q937857"  # occupation: association football player
FEMALE = "Q6581072"

CONTINENTS = {
    "africa": "Q15",
    "asia": "Q48",
    "south_america": "Q18",
    "north_america": "Q49",
    "oceania": "Q55643",
    "europe": "Q46",
}


@dataclass(frozen=True)
class DiscoveryProfile:
    name: str
    limit: int
    min_sitelinks: int = 10
    female_only: bool = False
    continent_qid: str | None = None
    require_team: bool = True

    def query(self) -> str:
        prefixes = (
            "PREFIX wd: <http://www.wikidata.org/entity/>\n"
            "PREFIX wdt: <http://www.wikidata.org/prop/direct/>\n"
            "PREFIX wikibase: <http://wikiba.se/ontology#>\n"
        )
        filters = [f"?item wdt:P106 wd:{FOOTBALLER} .", "?item wikibase:sitelinks ?links ."]
        if self.require_team:
            filters.append("FILTER EXISTS { ?item wdt:P54 ?team . }")
        if self.female_only:
            filters.append(f"?item wdt:P21 wd:{FEMALE} .")
        if self.continent_qid:
            filters.append(f"?item wdt:P27 ?country . ?country wdt:P30 wd:{self.continent_qid} .")
        body = "\n  ".join(filters)
        return (
            prefixes
            + "SELECT DISTINCT ?item ?links WHERE {\n  "
            + body
            + f"\n  FILTER(?links >= {self.min_sitelinks})\n}}\nORDER BY DESC(?links)\nLIMIT {self.limit}"
        )


def threshold_profiles(min_sitelinks: int, cap: int) -> list[DiscoveryProfile]:
    """Everyone at or above ``min_sitelinks`` (up to ``cap``), plus regional and women extras.

    The extras reach a little below the global bar so that well-known players from
    under-represented regions are included; they are bounded so they never dominate.
    """
    floor = max(min_sitelinks, 1)
    profiles = [
        DiscoveryProfile("global", cap, min_sitelinks=floor),
        DiscoveryProfile("women", max(int(cap * 0.04), 1), min_sitelinks=max(floor // 2, 8), female_only=True),
    ]
    for name in ("africa", "asia", "south_america", "north_america", "oceania"):
        profiles.append(DiscoveryProfile(name, max(int(cap * 0.02), 1), min_sitelinks=max(floor * 2 // 3, 10),
                                         continent_qid=CONTINENTS[name]))
    return profiles


def default_profiles(total: int) -> list[DiscoveryProfile]:
    """Split a target size into a balanced set of discovery profiles (quota strategy)."""
    women = max(int(total * 0.12), 1)
    per_continent = max(int(total * 0.05), 1)
    global_men = max(total - women - per_continent * 5, 1)
    profiles = [
        DiscoveryProfile("global", global_men, min_sitelinks=30),
        DiscoveryProfile("women", women, min_sitelinks=8, female_only=True),
    ]
    for name in ("africa", "asia", "south_america", "north_america", "oceania"):
        profiles.append(DiscoveryProfile(name, per_continent, min_sitelinks=12, continent_qid=CONTINENTS[name]))
    return profiles


def _parse(rows: list[dict]) -> list[tuple[str, int]]:
    return [(row["item"]["value"].rsplit("/", 1)[-1], int(row["links"]["value"])) for row in rows]


async def discover(client: WikidataClient, profiles: list[DiscoveryProfile], target: int) -> list[tuple[str, int]]:
    """Return up to ``target`` unique (qid, sitelinks) pairs.

    Targeted profiles (women, each continent) are collected first so they are guaranteed a
    place; the global profile then fills the remaining slots in sitelink order. Profiles
    overlap, so the global query over-fetches to make up for duplicates. With threshold
    profiles the global query usually returns fewer rows than ``target``: everyone above
    the bar is then included.
    """
    found: dict[str, int] = {}
    global_profiles = [p for p in profiles if p.name == "global"]
    for profile in (p for p in profiles if p.name != "global"):
        for qid, links in _parse(await client.sparql(profile.query(), discovery=True)):
            found[qid] = max(found.get(qid, 0), links)
    for profile in global_profiles:
        widened = DiscoveryProfile(profile.name, target + len(found), profile.min_sitelinks,
                                   require_team=profile.require_team)
        for qid, links in _parse(await client.sparql(widened.query(), discovery=True)):
            if len(found) >= target:
                break
            found.setdefault(qid, links)
    return sorted(found.items(), key=lambda kv: kv[1], reverse=True)[:target]
