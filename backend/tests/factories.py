"""Builders for small, synthetic football datasets used by tests.

Tests never depend on the real Wikidata import: each one creates exactly the footballers it
needs, then runs the real features builder so eligibility, tiers and similarity inputs are
computed by production code.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_config import get_game_config
from app.models import (
    Club,
    ClubLeague,
    Competition,
    Continent,
    Country,
    DataSource,
    League,
    NationalTeam,
    Player,
    PlayerAlias,
    PlayerClubHistory,
    PlayerNationality,
    PlayerNationalTeam,
    PlayerPosition,
    PlayerTrophy,
    Position,
    Trophy,
)
from app.services.football.features_builder import rebuild_features
from app.services.football.text import normalize_name


@dataclass
class Spell:
    club: Club
    start: int | None
    end: int | None
    loan: bool = False
    youth: bool = False


@dataclass
class FootballWorld:
    db: AsyncSession
    countries: dict[str, Country] = field(default_factory=dict)
    clubs: dict[str, Club] = field(default_factory=dict)
    leagues: dict[str, League] = field(default_factory=dict)
    teams: dict[str, NationalTeam] = field(default_factory=dict)
    trophies: dict[str, Trophy] = field(default_factory=dict)
    players: dict[str, Player] = field(default_factory=dict)
    _source_id: uuid.UUID | None = None
    _positions: dict[str, uuid.UUID] = field(default_factory=dict)

    async def source_id(self) -> uuid.UUID:
        if self._source_id is None:
            self._source_id = (await self.db.execute(
                select(DataSource.id).where(DataSource.code == "system"))).scalar_one()
        return self._source_id

    async def position_id(self, code: str) -> uuid.UUID:
        if not self._positions:
            self._positions = {r.code: r.id for r in await self.db.execute(select(Position.code, Position.id))}
        return self._positions[code]

    async def country(self, name: str, iso2: str, continent: str, demonym: str | None = None) -> Country:
        continent_id = (await self.db.execute(select(Continent.id).where(Continent.code == continent))).scalar_one()
        country = Country(name=name, iso2=iso2, demonym=demonym, continent_id=continent_id)
        self.db.add(country)
        await self.db.flush()
        self.countries[name] = country
        team = NationalTeam(name=f"{name} national football team", country_id=country.id, team_level="senior",
                            gender="men")
        self.db.add(team)
        await self.db.flush()
        self.teams[name] = team
        return country

    async def league(self, name: str, country: str, tier: int = 1) -> League:
        competition = Competition(name=name, competition_type="domestic_league",
                                  country_id=self.countries[country].id)
        self.db.add(competition)
        await self.db.flush()
        league = League(competition_id=competition.id, country_id=self.countries[country].id, tier=tier)
        self.db.add(league)
        await self.db.flush()
        self.leagues[name] = league
        return league

    async def club(self, name: str, country: str, league: str | None = None) -> Club:
        club = Club(name=name, normalized_name=normalize_name(name), country_id=self.countries[country].id)
        self.db.add(club)
        await self.db.flush()
        if league:
            source_id = await self.source_id()
            self.db.add(ClubLeague(club_id=club.id, league_id=self.leagues[league].id, source_id=source_id))
        self.clubs[name] = club
        return club

    async def trophy(self, name: str, prestige: int = 5) -> Trophy:
        trophy = Trophy(name=name, normalized_name=normalize_name(name), trophy_type="individual_award",
                        prestige=prestige)
        self.db.add(trophy)
        await self.db.flush()
        self.trophies[name] = trophy
        return trophy

    async def player(self, name: str, *, nationality: str | list[str], positions: list[str] | None = None,
                     spells: list[tuple[str, int | None, int | None]] | None = None, birth_year: int = 1990,
                     caps: int | None = 20, national_team: str | None = None, awards: list[str] | None = None,
                     sitelinks: int = 40, aliases: list[str] | None = None, playing_status: str | None = None,
                     is_deceased: bool | None = None, height_cm: int | None = None,
                     preferred_foot: str | None = None, career_start: int | None = None,
                     loans: set[str] | None = None) -> Player:
        source = await self.source_id()
        nationalities = [nationality] if isinstance(nationality, str) else nationality
        spells = spells if spells is not None else []
        player = Player(
            full_name=name, normalized_name=normalize_name(name), birth_year=birth_year,
            birth_country_id=self.countries[nationalities[0]].id, gender="male", sitelinks_count=sitelinks,
            popularity_score=float(sitelinks), playing_status=playing_status, is_deceased=is_deceased,
            height_cm=height_cm, preferred_foot=preferred_foot,
            career_start_year=career_start or min((s[1] for s in spells if s[1]), default=birth_year + 18),
        )
        self.db.add(player)
        await self.db.flush()
        for alias in [name, *(aliases or [])]:
            self.db.add(PlayerAlias(player_id=player.id, alias=alias, normalized_alias=normalize_name(alias),
                                    alias_type="label" if alias == name else "alias", source_id=source))
        for country in nationalities:
            self.db.add(PlayerNationality(player_id=player.id, country_id=self.countries[country].id,
                                          nationality_type="citizenship", source_id=source))
        for index, code in enumerate(["CF"] if positions is None else positions):
            self.db.add(PlayerPosition(player_id=player.id, position_id=await self.position_id(code),
                                       is_primary=index == 0, source_id=source))
        for club, start, end in spells:
            self.db.add(PlayerClubHistory(player_id=player.id, club_id=self.clubs[club].id, start_year=start,
                                          end_year=end, is_loan=club in (loans or set()), source_id=source))
        team = national_team or (nationalities[0] if caps is not None else None)
        if team:
            self.db.add(PlayerNationalTeam(player_id=player.id, national_team_id=self.teams[team].id, caps=caps,
                                           source_id=source))
        for award in awards or []:
            self.db.add(PlayerTrophy(player_id=player.id, trophy_id=self.trophies[award].id, source_id=source))
        await self.db.flush()
        self.players[name] = player
        return player

    async def finish(self) -> None:
        """Commit and compute features/eligibility with the production builder."""
        await self.db.commit()
        await rebuild_features(self.db, config=get_game_config(), current_year=2026)


async def build_world(db: AsyncSession) -> FootballWorld:
    """A compact but realistic world: 3 leagues, 8 clubs, 14 footballers (13 game-eligible)."""
    w = FootballWorld(db)
    await w.country("England", "GB", "EU", "English")
    await w.country("Spain", "ES", "EU", "Spanish")
    await w.country("Argentina", "AR", "SA", "Argentine")
    await w.country("Brazil", "BR", "SA", "Brazilian")
    await w.country("France", "FR", "EU", "French")
    await w.country("Portugal", "PT", "EU", "Portuguese")
    await w.country("Nigeria", "NG", "AF", "Nigerian")
    await w.country("Czech Republic", "CZ", "EU", "Czech")
    await w.league("Premier League", "England")
    await w.league("La Liga", "Spain")
    await w.league("Ligue 1", "France")
    await w.club("Manchester United", "England", "Premier League")
    await w.club("Arsenal", "England", "Premier League")
    await w.club("Chelsea", "England", "Premier League")
    await w.club("Real Madrid", "Spain", "La Liga")
    await w.club("Barcelona", "Spain", "La Liga")
    await w.club("Paris Saint-Germain", "France", "Ligue 1")
    await w.club("Lyon", "France", "Ligue 1")
    await w.club("Newell's Old Boys", "Argentina")
    await w.trophy("Ballon d'Or", 10)
    await w.trophy("Golden Boy", 4)

    await w.player("Lionel Messi", nationality="Argentina", positions=["W", "CF"], birth_year=1987,
                   spells=[("Barcelona", 2004, 2021), ("Paris Saint-Germain", 2021, 2023)], awards=["Ballon d'Or"],
                   sitelinks=200, caps=180, aliases=["Leo Messi"], playing_status="active", preferred_foot="left",
                   height_cm=170)
    await w.player("Cristiano Ronaldo", nationality="Portugal", positions=["W", "CF"], birth_year=1985,
                   spells=[("Manchester United", 2003, 2009), ("Real Madrid", 2009, 2018)],
                   awards=["Ballon d'Or"], sitelinks=190, caps=200, playing_status="active", preferred_foot="right",
                   height_cm=187)
    await w.player("Neymar", nationality="Brazil", positions=["W"], birth_year=1992,
                   spells=[("Barcelona", 2013, 2017), ("Paris Saint-Germain", 2017, 2023)], sitelinks=150)
    await w.player("Kylian Mbappé", nationality="France", positions=["CF", "W"], birth_year=1998,
                   spells=[("Paris Saint-Germain", 2017, 2024), ("Real Madrid", 2024, None)],
                   awards=["Golden Boy"], sitelinks=140, playing_status="active")
    await w.player("Thierry Henry", nationality="France", positions=["CF"], birth_year=1977,
                   spells=[("Arsenal", 1999, 2007), ("Barcelona", 2007, 2010)], sitelinks=120,
                   playing_status="retired")
    await w.player("David Beckham", nationality="England", positions=["WM"], birth_year=1975,
                   spells=[("Manchester United", 1993, 2003), ("Real Madrid", 2003, 2007)], sitelinks=130,
                   playing_status="retired")
    await w.player("Wayne Rooney", nationality="England", positions=["CF"], birth_year=1985,
                   spells=[("Manchester United", 2004, 2017)], sitelinks=110, playing_status="retired")
    await w.player("Frank Lampard", nationality="England", positions=["CM"], birth_year=1978,
                   spells=[("Chelsea", 2001, 2014)], sitelinks=100, playing_status="retired")
    await w.player("Sergio Ramos", nationality="Spain", positions=["CB"], birth_year=1986,
                   spells=[("Real Madrid", 2005, 2021), ("Paris Saint-Germain", 2021, 2023)], sitelinks=105)
    await w.player("Xavi", nationality="Spain", positions=["CM"], birth_year=1980,
                   spells=[("Barcelona", 1998, 2015)], sitelinks=95, playing_status="retired")
    await w.player("Karim Benzema", nationality="France", positions=["CF"], birth_year=1987,
                   spells=[("Lyon", 2004, 2009), ("Real Madrid", 2009, 2023)], awards=["Ballon d'Or"], sitelinks=115)
    await w.player("Jay-Jay Okocha", nationality="Nigeria", positions=["AM"], birth_year=1973,
                   spells=[("Paris Saint-Germain", 1998, 2002)], sitelinks=60, playing_status="retired")
    await w.player("Petr Čech", nationality="Czech Republic", caps=124, positions=["GK"],
                   birth_year=1982, spells=[("Chelsea", 2004, 2015), ("Arsenal", 2015, 2019)], sitelinks=80)
    await w.player("Unknown Prospect", nationality="Brazil", positions=["CF"], birth_year=2006, spells=[],
                   sitelinks=2, caps=None)
    await w.finish()
    return w
