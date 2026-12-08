"""Load transformed Wikidata records into the football schema.

* Entities are matched through ``external_ids`` (QID -> internal UUID); countries may also
  be matched by ISO code so that two Wikidata items for one football nation share a row.
* Facts are replaced *per source*: rows previously loaded from Wikidata for the affected
  players are deleted and re-inserted, while facts from other sources are untouched.
  This makes re-running an import idempotent.
* Every fact row carries provenance (source, source record, statement id, retrieval time).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.bulk import bulk_insert, bulk_update, chunks
from app.models import (
    Club,
    ClubLeague,
    ClubName,
    Competition,
    Confederation,
    Continent,
    Country,
    ExternalId,
    League,
    NationalTeam,
    Player,
    PlayerAlias,
    PlayerClubHistory,
    PlayerFieldProvenance,
    PlayerNationality,
    PlayerNationalTeam,
    PlayerPosition,
    PlayerTrophy,
    Position,
    Trophy,
)
from app.models.football.provenance import EXTERNAL_ENTITY_COLUMNS
from app.services.football.text import normalize_name
from ingestion.transformers.wikidata import TransformResult


@dataclass
class LoadStats:
    countries: int = 0
    leagues: int = 0
    clubs: int = 0
    national_teams: int = 0
    trophies: int = 0
    players_inserted: int = 0
    players_updated: int = 0
    facts: dict[str, int] = field(default_factory=dict)

    def merge(self, other: LoadStats) -> None:
        for name in ("countries", "leagues", "clubs", "national_teams", "trophies", "players_inserted",
                     "players_updated"):
            setattr(self, name, getattr(self, name) + getattr(other, name))
        for key, value in other.facts.items():
            self.facts[key] = self.facts.get(key, 0) + value


class ExternalIdIndex:
    def __init__(self, db: AsyncSession, source_id: uuid.UUID) -> None:
        self.db = db
        self.source_id = source_id

    async def resolve(self, entity_type: str, ids: Iterable[str]) -> dict[str, uuid.UUID]:
        id_list = list(dict.fromkeys(ids))
        if not id_list:
            return {}
        column = getattr(ExternalId, EXTERNAL_ENTITY_COLUMNS[entity_type])
        out: dict[str, uuid.UUID] = {}
        for i in range(0, len(id_list), 5000):
            rows = await self.db.execute(
                select(ExternalId.external_id, column).where(
                    ExternalId.source_id == self.source_id, ExternalId.entity_type == entity_type,
                    ExternalId.external_id.in_(id_list[i:i + 5000]))
            )
            out.update({r[0]: r[1] for r in rows})
        return out

    async def register(self, entity_type: str, mapping: dict[str, uuid.UUID]) -> None:
        column = EXTERNAL_ENTITY_COLUMNS[entity_type]
        rows = [
            {"source_id": self.source_id, "entity_type": entity_type, "external_id": qid, column: entity_id,
             "url": f"https://www.wikidata.org/wiki/{qid}"}
            for qid, entity_id in mapping.items()
        ]
        await bulk_insert(self.db, ExternalId, rows)


class WikidataLoader:
    def __init__(self, db: AsyncSession, source_id: uuid.UUID) -> None:
        self.db = db
        self.source_id = source_id
        self.ids = ExternalIdIndex(db, source_id)
        self._continents: dict[str, uuid.UUID] = {}
        self._confederations: dict[str, uuid.UUID] = {}
        self._positions: dict[str, uuid.UUID] = {}

    async def _load_reference(self) -> None:
        if not self._continents:
            self._continents = {c: i for c, i in await self.db.execute(select(Continent.code, Continent.id))}
            self._confederations = {
                c: i for c, i in await self.db.execute(select(Confederation.code, Confederation.id))}
            self._positions = {c: i for c, i in await self.db.execute(select(Position.code, Position.id))}

    async def _upsert(self, entity_type: str, model: Any, records: dict[str, dict],
                      preresolved: dict[str, uuid.UUID] | None = None) -> tuple[dict[str, uuid.UUID], int, int]:
        existing = await self.ids.resolve(entity_type, records)
        if preresolved:
            for qid, entity_id in preresolved.items():
                existing.setdefault(qid, entity_id)
        new_rows, updated_rows, new_map = [], [], {}
        for qid, values in records.items():
            if qid in existing:
                updated_rows.append({"id": existing[qid], **values})
            else:
                new_id = uuid.uuid4()
                existing[qid] = new_id
                new_map[qid] = new_id
                new_rows.append({"id": new_id, **values})
        await bulk_insert(self.db, model, new_rows, ignore_conflicts=False)
        await bulk_update(self.db, model, updated_rows)
        missing_ext = {q: existing[q] for q in records if q in new_map or (preresolved and q in preresolved)}
        await self.ids.register(entity_type, missing_ext)
        return existing, len(new_rows), len(updated_rows)

    # ------------------------------------------------------------------ reference entities
    async def load_countries(self, result: TransformResult) -> dict[str, uuid.UUID]:
        await self._load_reference()
        all_qids = list(result.country_alias)
        resolved = await self.ids.resolve("country", all_qids)
        # Match by ISO code before creating a new row (merges equivalent Wikidata items).
        isos = {c.iso2 for c in result.countries.values() if c.iso2}
        by_iso = {iso: cid for iso, cid in await self.db.execute(
            select(Country.iso2, Country.id).where(Country.iso2.in_(isos)))} if isos else {}
        iso3_taken = {iso: cid for iso, cid in await self.db.execute(
            select(Country.iso3, Country.id).where(Country.iso3.isnot(None)))}
        preresolved = {}
        records: dict[str, dict] = {}
        for qid, c in result.countries.items():
            if qid not in resolved and c.iso2 and c.iso2 in by_iso:
                preresolved[qid] = by_iso[c.iso2]
            target = resolved.get(qid) or preresolved.get(qid)
            iso2 = c.iso2 if not (c.iso2 in by_iso and by_iso[c.iso2] != target) else None
            iso3 = c.iso3 if not (c.iso3 in iso3_taken and iso3_taken[c.iso3] != target) else None
            records[qid] = {
                "name": c.name[:128], "demonym": (c.demonym or None) and c.demonym[:128], "iso2": iso2, "iso3": iso3,
                "kind": c.kind, "continent_id": self._continents.get(c.continent_code or ""),
                "confederation_id": self._confederations.get(c.confederation_code or ""),
                "dissolved_year": c.dissolved_year,
            }
        mapping, _, _ = await self._upsert("country", Country, records, preresolved)
        alias_map = {}
        for alias_qid, canonical in result.country_alias.items():
            if canonical in mapping:
                mapping[alias_qid] = mapping[canonical]
                if alias_qid not in resolved:
                    alias_map[alias_qid] = mapping[canonical]
        await self.ids.register("country", alias_map)
        return mapping

    async def load_leagues(self, result: TransformResult, countries: dict[str, uuid.UUID]) -> dict[str, uuid.UUID]:
        records = {
            qid: {"name": lg.name[:255], "competition_type": "domestic_league",
                  "gender": lg.gender, "country_id": countries.get(lg.country_qid or "")}
            for qid, lg in result.leagues.items()
        }
        competitions, _, _ = await self._upsert("competition", Competition, records)
        rows = [{"competition_id": competitions[qid], "country_id": countries.get(lg.country_qid or ""),
                 "tier": lg.tier} for qid, lg in result.leagues.items()]
        for chunk in chunks(rows, 3000):
            stmt = pg_insert(League.__table__).values(list(chunk))
            stmt = stmt.on_conflict_do_update(index_elements=["competition_id"],
                                              set_={"country_id": stmt.excluded.country_id,
                                                    "tier": stmt.excluded.tier})
            await self.db.execute(stmt)
        league_ids = {cid: lid for cid, lid in await self.db.execute(
            select(League.competition_id, League.id).where(League.competition_id.in_(list(competitions.values()))))}
        return {qid: league_ids[competitions[qid]] for qid in result.leagues if competitions[qid] in league_ids}

    async def load_clubs(self, result: TransformResult, countries: dict[str, uuid.UUID],
                         leagues: dict[str, uuid.UUID]) -> dict[str, uuid.UUID]:
        records = {
            qid: {"name": c.name[:255], "normalized_name": normalize_name(c.name)[:255],
                  "short_name": (c.short_name or None) and c.short_name[:128], "gender": c.gender,
                  "country_id": countries.get(c.country_qid or ""), "founded_year": c.founded_year,
                  "dissolved_year": c.dissolved_year}
            for qid, c in result.clubs.items()
        }
        clubs, _, _ = await self._upsert("club", Club, records)
        club_ids = list(clubs.values())
        if club_ids:
            await self.db.execute(delete(ClubName).where(ClubName.club_id.in_(club_ids)))
            await self.db.execute(delete(ClubLeague).where(ClubLeague.club_id.in_(club_ids),
                                                           ClubLeague.source_id == self.source_id))
        name_rows, league_rows = [], []
        for qid, c in result.clubs.items():
            for name, start, end in c.names:
                name_rows.append({"club_id": clubs[qid], "name": name[:255], "start_year": start, "end_year": end})
            for league_qid, start, end, statement_id in c.leagues:
                if league_qid in leagues and (start is None or end is None or end >= start):
                    league_rows.append({"club_id": clubs[qid], "league_id": leagues[league_qid], "start_year": start,
                                        "end_year": end, "source_id": self.source_id,
                                        "source_statement_id": statement_id})
        await bulk_insert(self.db, ClubName, name_rows)
        await bulk_insert(self.db, ClubLeague, league_rows)
        return clubs

    async def load_national_teams(self, result: TransformResult,
                                  countries: dict[str, uuid.UUID]) -> dict[str, uuid.UUID]:
        records = {
            qid: {"name": t.name[:255], "country_id": countries.get(t.country_qid or ""), "team_level": t.level,
                  "gender": t.gender}
            for qid, t in result.national_teams.items()
        }
        mapping, _, _ = await self._upsert("national_team", NationalTeam, records)
        return mapping

    async def load_trophies(self, result: TransformResult) -> dict[str, uuid.UUID]:
        records = {
            qid: {"name": t.name[:255], "normalized_name": normalize_name(t.name)[:255],
                  "trophy_type": "individual_award", "prestige": t.prestige}
            for qid, t in result.trophies.items()
        }
        mapping, _, _ = await self._upsert("trophy", Trophy, records)
        return mapping

    async def register_positions(self, result: TransformResult) -> None:
        await self._load_reference()
        await self.ids.register("position", {
            qid: self._positions[code] for qid, code in result.positions.items() if code in self._positions})

    # ------------------------------------------------------------------ players
    async def load(self, result: TransformResult, record_ids: dict[str, uuid.UUID],
                   retrieved: dict[str, datetime]) -> LoadStats:
        stats = LoadStats()
        countries = await self.load_countries(result)
        leagues = await self.load_leagues(result, countries)
        clubs = await self.load_clubs(result, countries, leagues)
        teams = await self.load_national_teams(result, countries)
        trophies = await self.load_trophies(result)
        await self.register_positions(result)
        stats.countries, stats.leagues, stats.clubs = len(countries), len(leagues), len(clubs)
        stats.national_teams, stats.trophies = len(teams), len(trophies)

        records: dict[str, dict] = {}
        for qid, p in result.players.items():
            birth, death = p.birth, p.death
            records[qid] = {
                "full_name": p.full_name[:255], "known_as": p.known_as, "native_name": (p.native_name or None)
                and p.native_name[:255],
                "normalized_name": normalize_name(p.known_as or p.full_name)[:255] or qid.lower(),
                "gender": p.gender,
                "date_of_birth": birth.date if birth else None,
                "birth_date_precision": birth.precision if birth else None,
                "birth_year": birth.year if birth else None,
                "birth_place": (p.birth_place or None) and p.birth_place[:255],
                "birth_country_id": countries.get(p.birth_country_qid or ""),
                "is_deceased": p.is_deceased,
                "date_of_death": death.date if death else None,
                "death_year": death.year if death else None,
                "height_cm": p.height_cm, "preferred_foot": p.preferred_foot, "playing_status": p.playing_status,
                "career_start_year": p.career_start_year, "career_end_year": p.career_end_year,
                "description": p.description, "wikipedia_title": p.wikipedia_title,
                "image_commons_file": (p.image_file or None) and p.image_file[:512],
                "sitelinks_count": p.sitelinks, "popularity_score": float(p.sitelinks),
                "primary_source_id": self.source_id,
            }
        players, inserted, updated = await self._upsert("player", Player, records)
        stats.players_inserted, stats.players_updated = inserted, updated
        player_ids = [players[q] for q in result.players]

        fact_models = (PlayerAlias, PlayerNationality, PlayerPosition, PlayerClubHistory, PlayerNationalTeam,
                       PlayerTrophy)
        for model in fact_models:
            await self.db.execute(delete(model).where(model.player_id.in_(player_ids),
                                                      model.source_id == self.source_id))
        await self.db.execute(delete(PlayerFieldProvenance).where(
            PlayerFieldProvenance.player_id.in_(player_ids), PlayerFieldProvenance.source_id == self.source_id))

        aliases, nationalities, positions, spells, intl, awards, provenance = [], [], [], [], [], [], []
        for qid, p in result.players.items():
            pid = players[qid]
            prov = {"source_id": self.source_id, "source_record_id": record_ids.get(qid),
                    "retrieved_at": retrieved.get(qid)}
            for alias, kind, lang in p.aliases:
                aliases.append({"player_id": pid, "alias": alias[:255], "normalized_alias": normalize_name(alias)[:255],
                                "alias_type": kind, "language": lang and lang[:16], "source_statement_id": None,
                                **prov})
            for nat_type, ids in (("citizenship", p.citizenships), ("sporting", p.sporting_nationalities)):
                for country_qid in ids:
                    if country_qid in countries:
                        nationalities.append({"player_id": pid, "country_id": countries[country_qid],
                                              "nationality_type": nat_type, "source_statement_id": None, **prov})
            for code, position_qid, primary in p.positions:
                if code in self._positions:
                    positions.append({"player_id": pid, "position_id": self._positions[code], "is_primary": primary,
                                      "source_statement_id": position_qid, **prov})
            for s in p.spells:
                if s.club_qid not in clubs:
                    continue
                spells.append({
                    "player_id": pid, "club_id": clubs[s.club_qid],
                    "start_date": s.start.date if s.start else None,
                    "start_precision": s.start.precision if s.start else None,
                    "end_date": s.end.date if s.end else None,
                    "end_precision": s.end.precision if s.end else None,
                    "start_year": s.start.year if s.start else None, "end_year": s.end.year if s.end else None,
                    "is_loan": s.is_loan, "is_youth": s.is_youth, "appearances": s.appearances, "goals": s.goals,
                    "source_statement_id": s.statement_id, **prov})
            for t in p.international:
                if t.team_qid in teams:
                    intl.append({"player_id": pid, "national_team_id": teams[t.team_qid], "start_year": t.start_year,
                                 "end_year": t.end_year, "caps": t.caps, "goals": t.goals,
                                 "source_statement_id": t.statement_id, **prov})
            for a in p.awards:
                if a.trophy_qid in trophies:
                    awards.append({"player_id": pid, "trophy_id": trophies[a.trophy_qid], "year": a.year,
                                   "source_statement_id": a.statement_id, **prov})
            for field_name in ("date_of_birth", "birth_place", "birth_country_id", "is_deceased", "date_of_death",
                               "height_cm", "preferred_foot", "playing_status", "career_start_year",
                               "career_end_year", "gender"):
                value = records[qid][field_name]
                if value is not None:
                    provenance.append({"player_id": pid, "field_name": field_name, "source_id": self.source_id,
                                       "source_record_id": record_ids.get(qid), "value_repr": str(value)[:500],
                                       "retrieved_at": retrieved.get(qid),
                                       "confidence": 0.8 if field_name == "playing_status" else 1.0})

        for model, rows, name in ((PlayerAlias, aliases, "aliases"), (PlayerNationality, nationalities,
                                  "nationalities"), (PlayerPosition, positions, "positions"),
                                  (PlayerClubHistory, spells, "club_spells"),
                                  (PlayerNationalTeam, intl, "national_team_spells"), (PlayerTrophy, awards, "awards"),
                                  (PlayerFieldProvenance, provenance, "field_provenance")):
            await bulk_insert(self.db, model, rows)
            stats.facts[name] = len(rows)
        return stats
