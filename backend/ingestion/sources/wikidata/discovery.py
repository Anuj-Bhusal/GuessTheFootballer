"""Discovering which footballers to import.

A handful of SPARQL queries (not thousands) return candidate QIDs ranked by the number of
Wikipedia language editions (sitelinks), a robust recognisability signal. Several
profiles are combined so the set is global: top men, top women, and per-continent picks
so that Africa, Asia, the Americas and Oceania are not crowded out by European players.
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

    def query(self) -> str:
        prefixes = (
            "PREFIX wd: <http://www.wikidata.org/entity/>\n"
            "PREFIX wdt: <http://www.wikidata.org/prop/direct/>\n"
            "PREFIX wikibase: <http://wikiba.se/ontology#>\n"
        )
        filters = [f"?item wdt:P106 wd:{FOOTBALLER} .", "?item wikibase:sitelinks ?links ."]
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


def default_profiles(total: int) -> list[DiscoveryProfile]:
    """Split a target size into a balanced set of discovery profiles."""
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
    """Return ``target`` unique (qid, sitelinks) pairs.

    Targeted profiles (women, each continent) are collected first so they are guaranteed a
    place; the global profile then fills the remaining slots in sitelink order. Profiles
    overlap, so the global query over-fetches to make up for duplicates.
    """
    found: dict[str, int] = {}
    global_profiles = [p for p in profiles if p.name == "global"]
    for profile in (p for p in profiles if p.name != "global"):
        for qid, links in _parse(await client.sparql(profile.query(), discovery=True)):
            found[qid] = max(found.get(qid, 0), links)
    for profile in global_profiles:
        widened = DiscoveryProfile(profile.name, target + len(found), profile.min_sitelinks)
        for qid, links in _parse(await client.sparql(widened.query(), discovery=True)):
            if len(found) >= target:
                break
            found.setdefault(qid, links)
    return sorted(found.items(), key=lambda kv: kv[1], reverse=True)[:target]
