"""Transform staged Wikidata entities into normalised records ready for loading.

Facts are only produced when the source states them. Unknown values stay ``None``; the
pipeline never fills gaps with guesses (e.g. it never marks a player retired because they
are old, and never credits a player with a club's trophies).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.services.football.text import normalize_name
from ingestion.sources.wikidata import parse as wd
from ingestion.transformers import mappings as mp

MALE, FEMALE = "Q6581097", "Q6581072"
CENTIMETRE, METRE = "Q174728", "Q11573"
NATIONAL_TEAM_CLASS = "Q6979593"


@dataclass
class Issue:
    record_ref: str
    severity: str  # warning | error
    code: str
    message: str


@dataclass
class NCountry:
    qid: str
    name: str
    demonym: str | None
    iso2: str | None
    iso3: str | None
    continent_code: str | None
    confederation_code: str | None
    kind: str
    dissolved_year: int | None
    alias_qids: list[str] = field(default_factory=list)


@dataclass
class NLeague:
    qid: str
    name: str
    country_qid: str | None
    tier: int | None
    gender: str | None


@dataclass
class NClub:
    qid: str
    name: str
    short_name: str | None
    country_qid: str | None
    founded_year: int | None
    dissolved_year: int | None
    gender: str | None
    names: list[tuple[str, int | None, int | None]] = field(default_factory=list)
    leagues: list[tuple[str, int | None, int | None, str | None]] = field(default_factory=list)


@dataclass
class NNationalTeam:
    qid: str
    name: str
    country_qid: str | None
    level: str
    gender: str | None


@dataclass
class NTrophy:
    qid: str
    name: str
    prestige: int


@dataclass
class NSpell:
    club_qid: str
    start: wd.WikiTime | None
    end: wd.WikiTime | None
    is_loan: bool
    is_youth: bool
    appearances: int | None
    goals: int | None
    statement_id: str | None


@dataclass
class NIntlSpell:
    team_qid: str
    start_year: int | None
    end_year: int | None
    caps: int | None
    goals: int | None
    statement_id: str | None


@dataclass
class NAward:
    trophy_qid: str
    year: int | None
    statement_id: str | None


@dataclass
class NPlayer:
    qid: str
    full_name: str
    known_as: str | None
    native_name: str | None
    gender: str | None
    birth: wd.WikiTime | None
    birth_place: str | None
    birth_country_qid: str | None
    death: wd.WikiTime | None
    is_deceased: bool | None
    height_cm: int | None
    preferred_foot: str | None
    playing_status: str | None
    career_start_year: int | None
    career_end_year: int | None
    description: str | None
    wikipedia_title: str | None
    image_file: str | None
    sitelinks: int
    revision: int | None
    aliases: list[tuple[str, str, str | None]] = field(default_factory=list)  # (alias, type, lang)
    citizenships: list[str] = field(default_factory=list)
    sporting_nationalities: list[str] = field(default_factory=list)
    positions: list[tuple[str, str, bool]] = field(default_factory=list)  # (code, position qid, is_primary)
    spells: list[NSpell] = field(default_factory=list)
    international: list[NIntlSpell] = field(default_factory=list)
    awards: list[NAward] = field(default_factory=list)


@dataclass
class TransformResult:
    countries: dict[str, NCountry] = field(default_factory=dict)
    country_alias: dict[str, str] = field(default_factory=dict)  # any country qid -> canonical qid
    leagues: dict[str, NLeague] = field(default_factory=dict)
    clubs: dict[str, NClub] = field(default_factory=dict)
    national_teams: dict[str, NNationalTeam] = field(default_factory=dict)
    trophies: dict[str, NTrophy] = field(default_factory=dict)
    positions: dict[str, str] = field(default_factory=dict)  # position qid -> code
    players: dict[str, NPlayer] = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)

    def warn(self, ref: str, code: str, message: str) -> None:
        self.issues.append(Issue(ref, "warning", code, message))

    def error(self, ref: str, code: str, message: str) -> None:
        self.issues.append(Issue(ref, "error", code, message))


def _year(entity: dict[str, Any], prop: str) -> int | None:
    for s in wd.best_statements(entity, prop):
        parsed = wd.parse_time(s.value)
        if parsed:
            return parsed.year
    return None


def _quantity_int(entity: dict[str, Any], prop: str) -> int | None:
    for s in wd.best_statements(entity, prop):
        amount = wd.quantity_amount(s.value)
        if amount is not None:
            return int(amount)
    return None


class WikidataTransformer:
    def __init__(self, players: dict[str, dict], items: dict[str, dict], *, current_year: int | None = None) -> None:
        self.players_raw = players
        self.items = items
        self.current_year = current_year or datetime.now(UTC).year
        self.result = TransformResult()

    # ---------------------------------------------------------------- helpers
    def item(self, qid: str | None) -> dict | None:
        return self.items.get(qid) if qid else None

    def label_of(self, qid: str | None) -> str | None:
        entity = self.item(qid)
        return wd.label(entity) if entity else None

    def class_labels(self, entity: dict) -> list[str]:
        return [lbl for lbl in (self.label_of(c) for c in wd.item_values(entity, "P31")) if lbl]

    def canonical_country(self, qid: str | None) -> str | None:
        return self.result.country_alias.get(qid) if qid else None

    # ---------------------------------------------------------------- run
    def run(self) -> TransformResult:
        self._countries()
        self._positions()
        self._trophies()
        self._teams()
        for qid, entity in self.players_raw.items():
            try:
                player = self._player(qid, entity)
            except Exception as exc:  # noqa: BLE001 - one bad record must not abort the batch
                self.result.error(qid, "transform_failed", f"{type(exc).__name__}: {exc}")
                continue
            if player:
                self.result.players[qid] = player
        return self.result

    # ---------------------------------------------------------------- countries
    def _country_refs(self) -> Counter:
        """Every item used as a country, weighted by how often players reference it."""
        refs: Counter = Counter()
        for entity in self.players_raw.values():
            for prop in ("P27", "P1532"):
                for qid in wd.item_values(entity, prop):
                    refs[qid] += 3
        for qid, entity in self.items.items():
            if wd.first_string(entity, "P297"):  # the item is itself a country (e.g. a birthplace)
                refs[qid] += 1
            for country in wd.item_values(entity, "P17", best=True)[:1]:  # club/league/place country
                refs[country] += 1
        return refs

    def _countries(self) -> None:
        refs = self._country_refs()
        candidates: list[NCountry] = []
        for qid, _count in sorted(refs.items(), key=lambda kv: -kv[1]):
            entity = self.item(qid)
            if entity is None:
                continue
            name = wd.label(entity)
            if not name:
                continue
            iso2 = (wd.first_string(entity, "P297") or "").upper() or None
            iso3 = (wd.first_string(entity, "P298") or "").upper() or None
            dissolved = _year(entity, "P576")
            continent_codes = [c for c in (mp.map_continent(self.label_of(q))
                                           for q in wd.item_values(entity, "P30")) if c]
            confed = mp.confederation_for(iso2, continent_codes[0] if continent_codes else None, name)
            confed_continent = mp.CONFEDERATION_CONTINENT.get(confed or "")
            continent = (confed_continent if confed_continent in continent_codes
                         else (continent_codes[0] if continent_codes else confed_continent))
            if name.strip().lower() in mp.HOME_NATIONS:
                kind, continent, confed = "home_nation", "EU", "UEFA"
            elif dissolved and not iso2:
                kind = "historical"
            elif iso2:
                kind = "sovereign"
            else:
                kind = "other"
            demonym = wd.monolingual(entity, "P1549", "en")
            candidates.append(NCountry(qid=qid, name=name, demonym=demonym, iso2=iso2, iso3=iso3,
                                       continent_code=continent, confederation_code=confed, kind=kind,
                                       dissolved_year=dissolved))
        # Merge items that are the same football nation (e.g. "Netherlands" and "Kingdom of the
        # Netherlands" both carry ISO code NL). The most-referenced item becomes canonical.
        by_iso: dict[str, NCountry] = {}
        for country in candidates:  # already sorted by reference weight
            if country.iso2 and country.iso2 in by_iso:
                canonical = by_iso[country.iso2]
                canonical.alias_qids.append(country.qid)
                self.result.country_alias[country.qid] = canonical.qid
                continue
            if country.iso2:
                by_iso[country.iso2] = country
            if country.iso3 and any(c.iso3 == country.iso3 for c in self.result.countries.values()):
                country.iso3 = None
            self.result.countries[country.qid] = country
            self.result.country_alias[country.qid] = country.qid

    # ---------------------------------------------------------------- positions / awards
    def _positions(self) -> None:
        seen: set[str] = set()
        for entity in self.players_raw.values():
            seen.update(wd.item_values(entity, "P413"))
        for qid in seen:
            code = mp.map_position(self.label_of(qid))
            if code:
                self.result.positions[qid] = code
            else:
                self.result.warn(qid, "unmapped_position", f"position label {self.label_of(qid)!r} not mapped")

    def _trophies(self) -> None:
        seen: set[str] = set()
        for entity in self.players_raw.values():
            seen.update(wd.item_values(entity, "P166"))
        for qid in seen:
            entity = self.item(qid)
            name = self.label_of(qid)
            if not entity or not name:
                continue
            sports = wd.item_values(entity, "P641")
            class_labels = " ".join(self.class_labels(entity))
            if mp.is_football_award(name, sports) or mp.is_football_award(class_labels, []):
                self.result.trophies[qid] = NTrophy(qid=qid, name=name, prestige=mp.award_prestige(name))

    # ---------------------------------------------------------------- teams
    def _teams(self) -> None:
        team_ids: set[str] = set()
        for entity in self.players_raw.values():
            team_ids.update(wd.item_values(entity, "P54"))
        league_ids: set[str] = set()
        for qid in team_ids:
            entity = self.item(qid)
            name = self.label_of(qid)
            if not entity or not name:
                self.result.warn(qid, "missing_team_entity", "team referenced by a player was not retrieved")
                continue
            class_labels = self.class_labels(entity)
            if mp.is_other_sport_team(name, class_labels, wd.item_values(entity, "P641")):
                self.result.warn(qid, "non_football_team", f"team {name!r} is not an association football team")
                continue
            women = mp.is_women_label(name) or any(mp.is_women_label(c) for c in class_labels)
            country_qid = next(iter(wd.item_values(entity, "P17", best=True)), None) or next(
                iter(wd.item_values(entity, "P1532", best=True)), None)
            if NATIONAL_TEAM_CLASS in wd.item_values(entity, "P31") or mp.looks_like_national_team(name, class_labels):
                self.result.national_teams[qid] = NNationalTeam(
                    qid=qid, name=name, country_qid=self.canonical_country(country_qid),
                    level=mp.team_level(name), gender="women" if women else "men")
                continue
            club = NClub(qid=qid, name=name, short_name=wd.first_string(entity, "P1813"),
                         country_qid=self.canonical_country(country_qid), founded_year=_year(entity, "P571"),
                         dissolved_year=_year(entity, "P576"), gender="women" if women else None)
            for s in wd.statements(entity, "P1448"):
                if isinstance(s.value, dict) and s.value.get("text"):
                    start, end = s.qualifier_time("P580"), s.qualifier_time("P582")
                    club.names.append((s.value["text"], start.year if start else None, end.year if end else None))
            for s in wd.statements(entity, "P118"):
                if s.item:
                    start, end = s.qualifier_time("P580"), s.qualifier_time("P582")
                    club.leagues.append((s.item, start.year if start else None, end.year if end else None, s.id))
                    league_ids.add(s.item)
            self.result.clubs[qid] = club
        for qid in league_ids:
            entity = self.item(qid)
            name = self.label_of(qid)
            if not entity or not name:
                continue
            country_qid = next(iter(wd.item_values(entity, "P17", best=True)), None)
            tier = _quantity_int(entity, "P3983")
            self.result.leagues[qid] = NLeague(
                qid=qid, name=name, country_qid=self.canonical_country(country_qid),
                tier=tier if tier and 1 <= tier <= 15 else None,
                gender="women" if mp.is_women_label(name) else None)
        # Drop league links whose league entity could not be built.
        for club in self.result.clubs.values():
            club.leagues = [lg for lg in club.leagues if lg[0] in self.result.leagues]

    # ---------------------------------------------------------------- players
    def _player(self, qid: str, entity: dict) -> NPlayer | None:
        if "Q937857" not in wd.item_values(entity, "P106"):
            self.result.error(qid, "not_a_footballer", "entity lacks occupation association football player")
            return None
        label = wd.label(entity)
        if not label:
            self.result.error(qid, "missing_name", "entity has no usable label")
            return None

        gender_ids = wd.item_values(entity, "P21", best=True)
        gender = "male" if MALE in gender_ids else "female" if FEMALE in gender_ids else None
        birth = next((t for t in (wd.parse_time(s.value) for s in wd.best_statements(entity, "P569")) if t), None)
        death = next((t for t in (wd.parse_time(s.value) for s in wd.best_statements(entity, "P570")) if t), None)

        birth_place = birth_country = None
        for place_qid in wd.item_values(entity, "P19", best=True)[:1]:
            place = self.item(place_qid)
            birth_place = self.label_of(place_qid)
            if place and wd.first_string(place, "P297"):
                birth_country = self.canonical_country(place_qid)
            elif place:
                birth_country = self.canonical_country(next(iter(wd.item_values(place, "P17", best=True)), None))

        height = None
        for s in wd.best_statements(entity, "P2048"):
            amount = wd.quantity_amount(s.value)
            unit = (s.value or {}).get("unit", "") if isinstance(s.value, dict) else ""
            if amount is None:
                continue
            if unit.endswith(METRE):
                amount *= 100
            elif not unit.endswith(CENTIMETRE):
                continue
            height = round(amount)
            break

        foot = None
        for s in wd.best_statements(entity, "P552"):
            foot = mp.map_foot(self.label_of(s.item))
            if foot:
                break

        player = NPlayer(
            qid=qid,
            full_name=wd.first_string(entity, "P1477") or label,
            known_as=label,
            native_name=wd.first_string(entity, "P1559"),
            gender=gender,
            birth=birth,
            birth_place=birth_place,
            birth_country_qid=birth_country,
            death=death,
            is_deceased=True if death else None,
            height_cm=height,
            preferred_foot=foot,
            playing_status=None,
            career_start_year=None,
            career_end_year=None,
            description=wd.description(entity),
            wikipedia_title=wd.enwiki_title(entity),
            image_file=wd.first_string(entity, "P18"),
            sitelinks=wd.sitelinks_count(entity),
            revision=entity.get("lastrevid"),
        )

        # Aliases: labels in other languages, aliases, birth name, nicknames, native name.
        alias_rows: dict[str, tuple[str, str, str | None]] = {}

        def add_alias(text: str | None, kind: str, lang: str | None) -> None:
            if not text:
                return
            key = normalize_name(text)
            if len(key) < 2 or key in alias_rows:
                return
            alias_rows[key] = (text.strip(), kind, lang)

        add_alias(label, "label", "en")
        add_alias(player.full_name, "full_name", None)
        for text, lang in wd.all_labels(entity):
            add_alias(text, "label", lang)
        for text, lang in wd.aliases(entity):
            add_alias(text, "alias", lang)
        for s in wd.statements(entity, "P1449"):
            if isinstance(s.value, dict):
                add_alias(s.value.get("text"), "nickname", s.value.get("language"))
        add_alias(player.native_name, "native_name", None)
        player.aliases = list(alias_rows.values())

        # Nationalities (citizenship and sporting nationality kept separate).
        player.citizenships = list(dict.fromkeys(
            c for c in (self.canonical_country(q) for q in wd.item_values(entity, "P27")) if c))
        player.sporting_nationalities = list(dict.fromkeys(
            c for c in (self.canonical_country(q) for q in wd.item_values(entity, "P1532")) if c))

        # Positions: preferred-rank statement (or the first listed) is primary.
        position_statements = wd.statements(entity, "P413")
        seen_codes: set[str] = set()
        for index, s in enumerate(position_statements):
            code = self.result.positions.get(s.item or "")
            if not code or code in seen_codes:
                continue
            seen_codes.add(code)
            player.positions.append((code, s.item or "", index == 0 or s.rank == "preferred"))
        if player.positions and sum(p[2] for p in player.positions) != 1:
            player.positions = [(c, q, i == 0) for i, (c, q, _) in enumerate(player.positions)]

        # Club spells and national-team spells (P54 "member of sports team").
        for s in wd.statements(entity, "P54"):
            team_qid = s.item
            if not team_qid:
                continue
            start, end = s.qualifier_time("P580"), s.qualifier_time("P582")
            apps, goals = s.qualifier_int("P1350"), s.qualifier_int("P1351")
            if team_qid in self.result.national_teams:
                player.international.append(NIntlSpell(
                    team_qid=team_qid, start_year=start.year if start else None, end_year=end.year if end else None,
                    caps=apps, goals=goals, statement_id=s.id))
            elif team_qid in self.result.clubs:
                transaction_labels = [self.label_of(t) or "" for t in s.qualifier_item("P1642")]
                is_loan = any("loan" in t.lower() for t in transaction_labels)
                player.spells.append(NSpell(
                    club_qid=team_qid, start=start, end=end, is_loan=is_loan,
                    is_youth=mp.is_youth_label(self.label_of(team_qid)),
                    appearances=apps, goals=goals, statement_id=s.id))

        for s in wd.statements(entity, "P166"):
            if s.item in self.result.trophies:
                when = s.qualifier_time("P585")
                player.awards.append(NAward(trophy_qid=s.item, year=when.year if when else None, statement_id=s.id))

        self._career(player, entity)
        return player

    def _career(self, player: NPlayer, entity: dict) -> None:
        """Career years and playing status, only from positive evidence."""
        work_start = _year(entity, "P2031")
        work_end = _year(entity, "P2032")
        senior = [s for s in player.spells if not s.is_youth]
        start_years = [s.start.year for s in senior if s.start]
        player.career_start_year = work_start or (min(start_years) if start_years else None)

        if player.death:
            # A deceased person is no longer playing; this is a logical consequence, not a guess.
            player.playing_status = "retired"
        elif work_end:
            player.playing_status = "retired"
        else:
            open_recent = [s for s in senior if s.end is None and s.start and s.start.year >= self.current_year - 6]
            if open_recent:
                player.playing_status = "active"
        if work_end:
            player.career_end_year = work_end
        elif player.playing_status == "retired":
            end_years = [s.end.year for s in senior if s.end]
            if end_years and all(s.end for s in senior):
                player.career_end_year = max(end_years)
