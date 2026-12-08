"""Extract players and their referenced entities from the Wikidata API into staging."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from app.core.logging import get_logger
from ingestion.extractors.references import MAX_DEPTH, follow, player_references
from ingestion.jobs import JobTracker
from ingestion.sources.wikidata import parse as wd
from ingestion.sources.wikidata.client import ENTITY_BATCH_SIZE, WikidataClient
from ingestion.staging.store import StagedRecord, StagingStore

log = get_logger("ingestion.extract")


def chunks(items: list[str], size: int) -> Iterable[list[str]]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


class WikidataApiExtractor:
    def __init__(self, client: WikidataClient, store: StagingStore, job: JobTracker,
                 refresh_after: timedelta | None) -> None:
        self.client = client
        self.store = store
        self.job = job
        self.refresh_after = refresh_after

    async def _fetch_and_stage(self, kind: str, ids: list[str]) -> int:
        staged = 0
        for batch in chunks(ids, ENTITY_BATCH_SIZE):
            entities = await self.client.get_entities(batch)
            now = datetime.now(UTC)
            records = []
            for requested_id, entity in entities.items():
                if entity.get("type") != "item":
                    continue
                # Players are keyed by their canonical id (merges redirects); items by the id that
                # was referenced so lookups during transformation succeed.
                key = entity["id"] if kind == "player" else requested_id
                records.append(StagedRecord(kind, key, wd.trim_entity(entity, is_player=kind == "player"), now,
                                            str(entity.get("lastrevid") or "")))
            missing = set(batch) - set(entities)
            if missing:
                await self.job.record_issues("extract", [(m, "warning", "entity_missing",
                                                          "entity not returned by Wikidata") for m in missing])
            staged += await self.store.upsert(records)
            await self.store.db.commit()
        return staged

    async def extract_players(self, qids: list[str]) -> int:
        fresh = await self.store.fresh_ids("player", qids, self.refresh_after)
        todo = [q for q in qids if q not in fresh]
        log.info("extract_players", requested=len(qids), already_fresh=len(fresh), fetching=len(todo))
        staged = 0
        for i, batch in enumerate(chunks(todo, ENTITY_BATCH_SIZE * 4)):
            staged += await self._fetch_and_stage("player", batch)
            await self.job.checkpoint(players_extracted=min((i + 1) * ENTITY_BATCH_SIZE * 4, len(todo)))
        return staged

    async def extract_changed_players(self, qids: list[str]) -> list[str]:
        """Incremental mode: refetch only players whose Wikidata revision changed."""
        known = await self.store.revisions("player", qids)
        changed: list[str] = []
        for batch in chunks(qids, ENTITY_BATCH_SIZE):
            current = await self.client.get_revisions(batch)
            for qid, rev in current.items():
                if known.get(qid) != str(rev):
                    changed.append(qid)
        if changed:
            await self._fetch_and_stage("player", changed)
        log.info("incremental_check", checked=len(qids), changed=len(changed))
        return changed

    async def extract_closure(self, player_ids: list[str]) -> int:
        """Fetch every item the players reference (teams, countries, places, ...) transitively."""
        players = await self.store.load("player", player_ids)
        pending: dict[str, set[str]] = defaultdict(set)
        for _, payload, _ in players.values():
            for qid, roles in player_references(payload).items():
                pending[qid] |= roles
        seen: set[tuple[str, str]] = {(q, r) for q, roles in pending.items() for r in roles}
        total = 0
        for depth in range(MAX_DEPTH):
            if not pending:
                break
            ids = list(pending)
            fresh = await self.store.fresh_ids("item", ids, self.refresh_after)
            to_fetch = [q for q in ids if q not in fresh]
            log.info("extract_items", depth=depth, referenced=len(ids), fetching=len(to_fetch))
            total += await self._fetch_and_stage("item", to_fetch)
            loaded = await self.store.load("item", ids)
            next_pending: dict[str, set[str]] = defaultdict(set)
            for qid, roles in pending.items():
                if qid not in loaded:
                    continue
                for next_qid, next_roles in follow(loaded[qid][1], roles).items():
                    for role in next_roles:
                        if (next_qid, role) not in seen:
                            seen.add((next_qid, role))
                            next_pending[next_qid].add(role)
            pending = next_pending
            await self.job.checkpoint(items_depth=depth + 1)
        return total


async def load_closure(store: StagingStore, players: dict[str, dict]) -> dict[str, dict]:
    """Read (without fetching) the staged items needed to transform ``players``."""
    pending: dict[str, set[str]] = defaultdict(set)
    for payload in players.values():
        for qid, roles in player_references(payload).items():
            pending[qid] |= roles
    items: dict[str, dict] = {}
    seen: set[tuple[str, str]] = {(q, r) for q, roles in pending.items() for r in roles}
    for _ in range(MAX_DEPTH):
        if not pending:
            break
        loaded = await store.load("item", [q for q in pending if q not in items])
        for qid, (_, payload, _) in loaded.items():
            items[qid] = payload
        next_pending: dict[str, set[str]] = defaultdict(set)
        for qid, roles in pending.items():
            if qid not in items:
                continue
            for next_qid, next_roles in follow(items[qid], roles).items():
                for role in next_roles:
                    if (next_qid, role) not in seen:
                        seen.add((next_qid, role))
                        next_pending[next_qid].add(role)
        pending = next_pending
    return items
