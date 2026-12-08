"""Rebuild ``football.player_features`` and game eligibility from the normalised fact tables.

Run after every import (``python -m ingestion.run_import features``). Pure computation over
data already in PostgreSQL; nothing is fetched or invented here. Estimates used purely for
similarity weighting (e.g. the length of a spell with an unknown end) never become facts.
"""

from __future__ import annotations

import bisect
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.game_config import DIFFICULTIES, GameConfig, get_game_config
from app.db.bulk import bulk_insert
from app.models import (
    Club,
    ClubLeague,
    Country,
    League,
    NationalTeam,
    Player,
    PlayerClubHistory,
    PlayerFeatures,
    PlayerNationality,
    PlayerNationalTeam,
    PlayerPosition,
    PlayerTrophy,
    Position,
)


@dataclass
class _Spell:
    club_id: uuid.UUID
    start: int | None
    end: int | None
    is_loan: bool


@dataclass
class _PlayerData:
    id: uuid.UUID
    birth_year: int | None
    career_start: int | None
    career_end: int | None
    status: str | None
    sitelinks: int | None
    popularity: float
    has_dob: bool
    has_birth_country: bool
    has_height: bool
    merged: bool
    citizenship: list[uuid.UUID] = field(default_factory=list)
    sporting: list[uuid.UUID] = field(default_factory=list)
    positions: list[tuple[str, str, bool]] = field(default_factory=list)  # code, category, primary
    spells: list[_Spell] = field(default_factory=list)
    senior_teams: list[uuid.UUID] = field(default_factory=list)
    caps: int | None = None
    any_national_team: bool = False
    trophies: list[uuid.UUID] = field(default_factory=list)


@dataclass
class FeatureStats:
    players: int = 0
    eligible: int = 0  # guessable: searchable and accepted as a guess
    answerable: int = 0  # may be chosen as a daily answer (still subject to the difficulty bands)
    tiers: dict[str, int] = field(default_factory=dict)
    rank_bands: bool = False  # True when the bands used popularity ranks rather than percentiles


def is_guessable(*, merged: bool, nationalities: list, clubs: int, career_start: int | None,
                 birth_year: int | None, has_position: bool, any_national_team: bool) -> bool:
    """Whether a player can be searched for and guessed.

    Requires evidence of a real football career, not just an occupation statement: at
    least one (non-youth) football club, plus a position, a national team or a second club.
    A missing position no longer hides an otherwise well-documented footballer; position
    feedback for such a player is "unknown", never "no".
    """
    return (not merged and bool(nationalities) and clubs >= 1
            and (career_start is not None or birth_year is not None)
            and (has_position or any_national_team or clubs >= 2))


def is_answerable(*, guessable: bool, clubs: int, has_position: bool, senior_national_team: bool) -> bool:
    """Whether a player may be a daily answer: guessable, a known position, and a substantial
    career (two clubs or a senior national team), so the hidden player is a real footballer
    whose clues are informative."""
    return guessable and has_position and (clubs >= 2 or senior_national_team)


def _spell_years(spell: _Spell, active: bool, current_year: int) -> float:
    if spell.start is None:
        return 1.0
    if spell.end is None:
        return float(max(current_year - spell.start, 0) + 0.5) if active else 1.0
    return float(max(spell.end - spell.start, 0) + 0.5)


def _overlaps(a_start: int | None, a_end: int | None, b_start: int | None, b_end: int | None) -> bool:
    if a_start is not None and b_end is not None and a_start > b_end:
        return False
    return not (b_start is not None and a_end is not None and b_start > a_end)


async def _load(db: AsyncSession, player_ids: list[uuid.UUID] | None) -> dict[uuid.UUID, _PlayerData]:
    stmt = select(
        Player.id, Player.birth_year, Player.career_start_year, Player.career_end_year, Player.playing_status,
        Player.sitelinks_count, Player.popularity_score, Player.date_of_birth, Player.birth_country_id,
        Player.height_cm, Player.merged_into_id,
    )
    if player_ids is not None:
        stmt = stmt.where(Player.id.in_(player_ids))
    players: dict[uuid.UUID, _PlayerData] = {}
    for r in await db.execute(stmt):
        players[r.id] = _PlayerData(
            id=r.id, birth_year=r.birth_year, career_start=r.career_start_year, career_end=r.career_end_year,
            status=r.playing_status, sitelinks=r.sitelinks_count, popularity=r.popularity_score or 0.0,
            has_dob=r.date_of_birth is not None or r.birth_year is not None,
            has_birth_country=r.birth_country_id is not None, has_height=r.height_cm is not None,
            merged=r.merged_into_id is not None)
    ids = list(players)
    if not ids:
        return players

    for part in [ids[i:i + 5000] for i in range(0, len(ids), 5000)]:
        for r in await db.execute(select(PlayerNationality.player_id, PlayerNationality.country_id,
                                         PlayerNationality.nationality_type)
                                  .where(PlayerNationality.player_id.in_(part))):
            target = players[r.player_id].sporting if r.nationality_type == "sporting" else \
                players[r.player_id].citizenship
            if r.country_id not in target:
                target.append(r.country_id)
        for r in await db.execute(select(PlayerPosition.player_id, Position.code, Position.category,
                                         PlayerPosition.is_primary)
                                  .join(Position, Position.id == PlayerPosition.position_id)
                                  .where(PlayerPosition.player_id.in_(part))):
            players[r.player_id].positions.append((r.code, r.category, r.is_primary))
        for r in await db.execute(select(PlayerClubHistory.player_id, PlayerClubHistory.club_id,
                                         PlayerClubHistory.start_year, PlayerClubHistory.end_year,
                                         PlayerClubHistory.is_loan)
                                  .where(PlayerClubHistory.player_id.in_(part),
                                         PlayerClubHistory.is_youth.is_(False))):
            players[r.player_id].spells.append(_Spell(r.club_id, r.start_year, r.end_year, r.is_loan))
        for r in await db.execute(select(PlayerNationalTeam.player_id, PlayerNationalTeam.national_team_id,
                                         PlayerNationalTeam.caps, NationalTeam.team_level)
                                  .join(NationalTeam, NationalTeam.id == PlayerNationalTeam.national_team_id)
                                  .where(PlayerNationalTeam.player_id.in_(part))):
            p = players[r.player_id]
            p.any_national_team = True
            if r.team_level == "senior":
                if r.national_team_id not in p.senior_teams:
                    p.senior_teams.append(r.national_team_id)
                if r.caps is not None:
                    p.caps = (p.caps or 0) + r.caps
        for r in await db.execute(select(PlayerTrophy.player_id, PlayerTrophy.trophy_id)
                                  .where(PlayerTrophy.player_id.in_(part))):
            if r.trophy_id not in players[r.player_id].trophies:
                players[r.player_id].trophies.append(r.trophy_id)
    return players


async def rebuild_features(db: AsyncSession, *, config: GameConfig | None = None,
                           current_year: int | None = None) -> FeatureStats:
    """Recompute features for every player. Commits."""
    config = config or get_game_config()
    current_year = current_year or datetime.now(UTC).year
    sim = config.similarity
    players = await _load(db, None)

    country_info = {r.id: (r.continent_id, r.confederation_id)
                    for r in await db.execute(select(Country.id, Country.continent_id, Country.confederation_id))}
    club_leagues: dict[uuid.UUID, list[tuple[uuid.UUID, int | None, int | None, int | None, uuid.UUID | None]]] = \
        defaultdict(list)
    for r in await db.execute(select(ClubLeague.club_id, ClubLeague.league_id, ClubLeague.start_year,
                                     ClubLeague.end_year, League.tier, League.country_id)
                              .join(League, League.id == ClubLeague.league_id)):
        club_leagues[r.club_id].append((r.league_id, r.start_year, r.end_year, r.tier, r.country_id))
    club_exists = {r[0] for r in await db.execute(select(Club.id))}

    rows: list[dict] = []
    eligibility: dict[uuid.UUID, tuple[bool, float]] = {}
    daily_pool: set[uuid.UUID] = set()
    for p in players.values():
        nationalities = p.sporting or p.citizenship
        continents = list(dict.fromkeys(c for c in (country_info.get(n, (None, None))[0] for n in nationalities) if c))
        confeds = list(dict.fromkeys(c for c in (country_info.get(n, (None, None))[1] for n in nationalities) if c))
        primary = next((code for code, _, is_primary in p.positions if is_primary), None)
        active = p.status == "active"

        club_years: dict[str, float] = defaultdict(float)
        league_years: dict[str, float] = defaultdict(float)
        league_countries: list[uuid.UUID] = []
        covered: set[int] = set()
        for spell in p.spells:
            if spell.club_id not in club_exists:
                continue
            years = _spell_years(spell, active, current_year) * (sim.loan_weight if spell.is_loan else 1.0)
            club_years[str(spell.club_id)] += years
            overlapping = [cl for cl in club_leagues.get(spell.club_id, [])
                           if _overlaps(spell.start, spell.end, cl[1], cl[2])]
            for league_id, _, _, tier, league_country in overlapping:
                tier_weight = sim.league_tier_weights.get(tier, sim.unknown_tier_weight) if tier else \
                    sim.unknown_tier_weight
                league_years[str(league_id)] += years * tier_weight / len(overlapping)
                if league_country and league_country not in league_countries:
                    league_countries.append(league_country)
            if spell.start is not None:
                end = spell.end if spell.end is not None else (current_year if active else spell.start)
                covered.update(range(spell.start, end + 1))

        start_years = [s.start for s in p.spells if s.start is not None]
        end_years = [s.end for s in p.spells if s.end is not None]
        career_start = p.career_start or (min(start_years) if start_years else None)
        if p.career_end:
            career_end = p.career_end
        elif active:
            career_end = current_year
        else:
            career_end = max(end_years) if end_years else None
        coverage = None
        if career_start and career_end and career_end >= career_start:
            coverage = min(1.0, len(covered) / (career_end - career_start + 1))

        dated = sum(1 for s in p.spells if s.start is not None)
        completeness = (
            0.10 * p.has_dob
            + 0.15 * bool(nationalities)
            + 0.15 * bool(p.positions)
            + 0.20 * (1.0 if len(club_years) >= 2 else 0.5 if club_years else 0.0)
            + 0.10 * (dated / len(p.spells) if p.spells else 0.0)
            + 0.10 * p.any_national_team
            + 0.05 * p.has_birth_country
            + 0.05 * p.has_height
            + 0.05 * (p.status is not None)
            + 0.05 * bool(p.trophies)
        )
        guessable = is_guessable(merged=p.merged, nationalities=nationalities, clubs=len(club_years),
                                 career_start=career_start, birth_year=p.birth_year,
                                 has_position=bool(p.positions), any_national_team=p.any_national_team)
        answerable = is_answerable(guessable=guessable, clubs=len(club_years), has_position=bool(p.positions),
                                   senior_national_team=bool(p.senior_teams))
        eligibility[p.id] = (guessable, round(min(completeness, 1.0), 3))
        if answerable:
            daily_pool.add(p.id)
        rows.append({
            "player_id": p.id,
            "nationality_ids": nationalities,
            "continent_ids": continents,
            "confederation_ids": confeds,
            "position_codes": [code for code, _, _ in p.positions],
            "primary_position": primary,
            "position_categories": list(dict.fromkeys(cat for _, cat, _ in p.positions)),
            "club_years": {k: round(v, 2) for k, v in club_years.items()},
            "league_years": {k: round(v, 2) for k, v in league_years.items()},
            "league_country_ids": league_countries,
            "trophy_ids": p.trophies,
            "senior_national_team_ids": p.senior_teams,
            "international_caps": p.caps,
            "career_start_year": career_start,
            "career_end_year": career_end,
            "club_history_coverage": round(coverage, 3) if coverage is not None else None,
            "popularity_percentile": 0.0,
            "difficulty_tiers": [],
            "extra": {"citizenship_ids": [str(c) for c in p.citizenship]},
        })

    # Popularity percentile within the guessable pool (a similarity tie-breaker), then difficulty
    # bands over the daily-answer pool: popularity rank for a large pool, percentile for a small one.
    eligible_pop = sorted(players[r["player_id"]].popularity for r in rows if eligibility[r["player_id"]][0])
    daily_pop = sorted(players[pid].popularity for pid in daily_pool)
    use_ranks = len(daily_pop) >= config.daily.rank_bands_min_pool
    stats = FeatureStats(players=len(rows), eligible=len(eligible_pop), answerable=len(daily_pop),
                         tiers=dict.fromkeys(DIFFICULTIES, 0), rank_bands=use_ranks)
    for row in rows:
        pid = row["player_id"]
        eligible, completeness = eligibility[pid]
        if not eligible or not eligible_pop:
            continue
        pop = players[pid].popularity
        percentile = bisect.bisect_left(eligible_pop, pop) / max(len(eligible_pop) - 1, 1)
        row["popularity_percentile"] = round(min(percentile, 1.0), 4)
        if pid not in daily_pool:
            continue
        # Rank 1 = most popular; ties share the better rank.
        rank = len(daily_pop) - bisect.bisect_right(daily_pop, pop) + 1
        daily_percentile = min(bisect.bisect_left(daily_pop, pop) / max(len(daily_pop) - 1, 1), 1.0)
        row["extra"]["popularity_rank"] = rank
        end_for_band = row["career_end_year"] or row["career_start_year"]
        for difficulty in DIFFICULTIES:
            band = config.daily.bands[difficulty]
            if use_ranks and (band.min_popularity_rank or band.max_popularity_rank):
                if band.min_popularity_rank and rank < band.min_popularity_rank:
                    continue
                if band.max_popularity_rank and rank > band.max_popularity_rank:
                    continue
            elif not band.min_popularity_percentile <= daily_percentile <= band.max_popularity_percentile:
                continue
            if completeness < band.min_profile_completeness:
                continue
            if band.min_career_end_year and (end_for_band is None or end_for_band < band.min_career_end_year):
                continue
            row["difficulty_tiers"].append(difficulty)
            stats.tiers[difficulty] += 1

    await db.execute(delete(PlayerFeatures))
    await bulk_insert(db, PlayerFeatures, rows, ignore_conflicts=False)
    for i in range(0, len(rows), 1000):
        await db.execute(update(Player), [
            {"id": r["player_id"], "is_game_eligible": eligibility[r["player_id"]][0],
             "profile_completeness": eligibility[r["player_id"]][1]}
            for r in rows[i:i + 1000]
        ])
    await db.commit()
    return stats
