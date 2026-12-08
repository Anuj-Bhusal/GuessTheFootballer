"""Per-challenge similarity rankings, computed once and kept in process memory.

Ranking compares the hidden footballer with every game-eligible player. It is cached per
(challenge, features version): when an import rebuilds features the ranking is recomputed,
while already-stored guesses keep the rank they were shown.
"""

from __future__ import annotations

import asyncio
import uuid
from collections import OrderedDict
from dataclasses import dataclass

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ServiceUnavailable
from app.core.game_config import get_game_config
from app.models import DailyChallenge
from app.services.football.profiles import PlayerProfile, load_profile, profile_cache
from app.services.football.similarity import rank_all

_MAX_ENTRIES = 12


@dataclass(frozen=True)
class Ranking:
    target: PlayerProfile
    pool: dict[uuid.UUID, PlayerProfile]
    ranks: dict[uuid.UUID, tuple[int, float]]

    @property
    def size(self) -> int:
        return len(self.ranks)

    def lookup(self, player_id: uuid.UUID) -> tuple[int, float] | None:
        return self.ranks.get(player_id)


class RankingCache:
    def __init__(self) -> None:
        self._entries: OrderedDict[tuple[uuid.UUID, str | None], Ranking] = OrderedDict()
        self._locks: dict[tuple[uuid.UUID, str | None], asyncio.Lock] = {}

    async def get(self, db: AsyncSession, redis: Redis | None, challenge: DailyChallenge) -> Ranking:
        pool = await profile_cache.get(db, redis)
        key = (challenge.id, profile_cache.version)
        if key in self._entries:
            self._entries.move_to_end(key)
            return self._entries[key]
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            if key in self._entries:
                return self._entries[key]
            target = pool.get(challenge.player_id) or await load_profile(db, challenge.player_id)
            if target is None:
                raise ServiceUnavailable("Today's challenge is being prepared. Try again shortly.",
                                         code="daily_unavailable")
            if target.id not in pool:  # answer became ineligible after a rebuild: keep it rankable
                pool = {**pool, target.id: target}
            config = get_game_config().similarity
            ranks = await asyncio.to_thread(rank_all, target, pool, config)
            ranking = Ranking(target=target, pool=pool, ranks=ranks)
            self._entries[key] = ranking
            while len(self._entries) > _MAX_ENTRIES:
                old_key, _ = self._entries.popitem(last=False)
                self._locks.pop(old_key, None)
        self._locks.pop(key, None)
        return ranking

    def clear(self) -> None:
        self._entries.clear()
        self._locks.clear()


ranking_cache = RankingCache()
