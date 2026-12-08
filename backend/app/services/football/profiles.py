"""In-memory cache of game-eligible player profiles (from ``football.player_features``).

Similarity ranking compares one player against the whole eligible pool, so profiles are
kept in process memory and reloaded when an import bumps ``football:features_version``
in Redis. ~1 KB per player: 100k players is ~100 MB, well within a worker's budget.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Player, PlayerFeatures

FEATURES_VERSION_KEY = "football:features_version"
_CHECK_INTERVAL_SECONDS = 15


@dataclass(frozen=True, slots=True)
class PlayerProfile:
    id: uuid.UUID
    name: str
    nationality_ids: frozenset[uuid.UUID]
    continent_ids: frozenset[uuid.UUID]
    position_codes: frozenset[str]
    primary_position: str | None
    position_categories: frozenset[str]
    club_years: dict[uuid.UUID, float]
    league_years: dict[uuid.UUID, float]
    trophy_ids: frozenset[uuid.UUID]
    senior_national_team_ids: frozenset[uuid.UUID]
    international_caps: int | None
    career_start_year: int | None
    career_end_year: int | None
    popularity_percentile: float
    difficulty_tiers: frozenset[str]


def profile_from_row(player_id: uuid.UUID, name: str, f: PlayerFeatures) -> PlayerProfile:
    return PlayerProfile(
        id=player_id,
        name=name,
        nationality_ids=frozenset(f.nationality_ids or ()),
        continent_ids=frozenset(f.continent_ids or ()),
        position_codes=frozenset(f.position_codes or ()),
        primary_position=f.primary_position,
        position_categories=frozenset(f.position_categories or ()),
        club_years={uuid.UUID(k): float(v) for k, v in (f.club_years or {}).items()},
        league_years={uuid.UUID(k): float(v) for k, v in (f.league_years or {}).items()},
        trophy_ids=frozenset(f.trophy_ids or ()),
        senior_national_team_ids=frozenset(f.senior_national_team_ids or ()),
        international_caps=f.international_caps,
        career_start_year=f.career_start_year,
        career_end_year=f.career_end_year,
        popularity_percentile=f.popularity_percentile or 0.0,
        difficulty_tiers=frozenset(f.difficulty_tiers or ()),
    )


class ProfileCache:
    def __init__(self) -> None:
        self._profiles: dict[uuid.UUID, PlayerProfile] = {}
        self._version: str | None = None
        self._loaded = False
        self._last_check = 0.0
        self._lock = asyncio.Lock()

    async def _remote_version(self, redis: Redis | None) -> str:
        if redis is None:
            return "local"
        try:
            return str(await redis.get(FEATURES_VERSION_KEY) or "0")
        except Exception:  # noqa: BLE001 - fall back to the cached data if Redis is unavailable
            return self._version or "0"

    async def get(self, db: AsyncSession, redis: Redis | None) -> dict[uuid.UUID, PlayerProfile]:
        now = time.monotonic()
        if self._loaded and now - self._last_check < _CHECK_INTERVAL_SECONDS:
            return self._profiles
        version = await self._remote_version(redis)
        self._last_check = now
        if self._loaded and version == self._version:
            return self._profiles
        async with self._lock:
            if self._loaded and version == self._version:
                return self._profiles
            rows = await db.execute(
                select(Player.id, Player.known_as, Player.full_name, PlayerFeatures)
                .join(PlayerFeatures, PlayerFeatures.player_id == Player.id)
                .where(Player.is_game_eligible.is_(True))
            )
            self._profiles = {r.id: profile_from_row(r.id, r.known_as or r.full_name, r.PlayerFeatures) for r in rows}
            self._version = version
            self._loaded = True
        return self._profiles

    @property
    def version(self) -> str | None:
        return self._version

    def invalidate(self) -> None:
        self._loaded = False


async def load_profile(db: AsyncSession, player_id: uuid.UUID) -> PlayerProfile | None:
    """Load one profile directly, even if the player is no longer game-eligible."""
    row = (await db.execute(
        select(Player.id, Player.known_as, Player.full_name, PlayerFeatures)
        .join(PlayerFeatures, PlayerFeatures.player_id == Player.id)
        .where(Player.id == player_id)
    )).first()
    return profile_from_row(row.id, row.known_as or row.full_name, row.PlayerFeatures) if row else None


profile_cache = ProfileCache()
