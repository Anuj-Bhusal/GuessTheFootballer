"""Bulk import from a Wikidata JSON dump (``latest-all.json.gz`` / ``.bz2``).

Use this for full-scale imports (hundreds of thousands of players) instead of the API.
Download the dump yourself from https://dumps.wikimedia.org/wikidatawiki/entities/ (~130 GB
compressed). The file is streamed line by line; memory use stays flat.

Pass 1 stages every association-football player. Subsequent passes stage the items they
reference (teams, countries, places, ...) following the same role rules as the API
extractor, until the reference closure is complete (at most ``MAX_DEPTH`` passes).
"""

from __future__ import annotations

import asyncio
import bz2
import gzip
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import orjson

from app.core.logging import get_logger
from ingestion.extractors.references import MAX_DEPTH, follow, player_references
from ingestion.jobs import JobTracker
from ingestion.sources.wikidata import parse as wd
from ingestion.staging.store import StagedRecord, StagingStore

log = get_logger("ingestion.dump")
FOOTBALLER = "Q937857"
STAGE_BATCH = 2000


def iter_dump(path: Path) -> Iterator[dict]:
    opener = gzip.open if path.suffix == ".gz" else bz2.open if path.suffix == ".bz2" else open
    with opener(path, "rb") as handle:
        for raw in handle:
            line = raw.strip()
            if line in (b"[", b"]", b""):
                continue
            if line.endswith(b","):
                line = line[:-1]
            try:
                yield orjson.loads(line)
            except orjson.JSONDecodeError:
                continue


def is_footballer(entity: dict) -> bool:
    return FOOTBALLER in wd.item_values(entity, "P106")


async def _flush(store: StagingStore, buffer: list[StagedRecord]) -> None:
    if buffer:
        await store.upsert(buffer)
        await store.db.commit()
        buffer.clear()


async def extract_from_dump(path: Path, store: StagingStore, job: JobTracker, *,
                            max_players: int | None = None) -> list[str]:
    stat = await asyncio.to_thread(path.stat)
    retrieved = datetime.fromtimestamp(stat.st_mtime, tz=UTC)
    buffer: list[StagedRecord] = []
    player_ids: list[str] = []
    pending: dict[str, set[str]] = defaultdict(set)
    for entity in iter_dump(path):
        if entity.get("type") != "item" or not is_footballer(entity):
            continue
        trimmed = wd.trim_entity(entity, is_player=True)
        buffer.append(StagedRecord("player", entity["id"], trimmed, retrieved, str(entity.get("lastrevid") or "")))
        player_ids.append(entity["id"])
        for qid, roles in player_references(trimmed).items():
            pending[qid] |= roles
        if len(buffer) >= STAGE_BATCH:
            await _flush(store, buffer)
            await job.checkpoint(dump_players=len(player_ids))
        if max_players and len(player_ids) >= max_players:
            break
    await _flush(store, buffer)
    log.info("dump_players_staged", players=len(player_ids))

    seen = {(q, r) for q, roles in pending.items() for r in roles}
    for depth in range(MAX_DEPTH):
        if not pending:
            break
        wanted = set(pending)
        found: dict[str, dict] = {}
        for entity in iter_dump(path):
            if entity.get("id") in wanted:
                trimmed = wd.trim_entity(entity, is_player=False)
                found[entity["id"]] = trimmed
                buffer.append(StagedRecord("item", entity["id"], trimmed, retrieved,
                                           str(entity.get("lastrevid") or "")))
                if len(buffer) >= STAGE_BATCH:
                    await _flush(store, buffer)
                if len(found) == len(wanted):
                    break
        await _flush(store, buffer)
        next_pending: dict[str, set[str]] = defaultdict(set)
        for qid, roles in pending.items():
            if qid in found:
                for next_qid, next_roles in follow(found[qid], roles).items():
                    for role in next_roles:
                        if (next_qid, role) not in seen:
                            seen.add((next_qid, role))
                            next_pending[next_qid].add(role)
        log.info("dump_items_pass", depth=depth, wanted=len(wanted), found=len(found))
        await job.checkpoint(dump_item_passes=depth + 1)
        pending = next_pending
    return player_ids
