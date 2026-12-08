"""Export / import staged Wikidata records as a compressed JSON-lines snapshot.

A snapshot lets anyone rebuild the exact same football database offline (tests, CI, a new
developer machine) by replaying it through the normal transform -> validate -> load path.
Each line keeps the original retrieval time and revision, so provenance is preserved.
"""

from __future__ import annotations

import gzip
from datetime import datetime
from pathlib import Path

import orjson
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SourceRecord
from ingestion.staging.store import StagedRecord, StagingStore


async def export_snapshot(db: AsyncSession, source_id, path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    stmt = (select(SourceRecord.entity_kind, SourceRecord.external_id, SourceRecord.source_revision,
                   SourceRecord.retrieved_at, SourceRecord.payload)
            .where(SourceRecord.source_id == source_id).order_by(SourceRecord.entity_kind, SourceRecord.external_id))
    with gzip.open(path, "wb", compresslevel=9) as handle:
        for row in await db.execute(stmt):
            handle.write(orjson.dumps({
                "kind": row.entity_kind, "id": row.external_id, "rev": row.source_revision,
                "retrieved_at": row.retrieved_at.isoformat(), "payload": row.payload,
            }) + b"\n")
            count += 1
    return count


async def import_snapshot(store: StagingStore, path: Path, batch: int = 2000) -> list[str]:
    players: list[str] = []
    buffer: list[StagedRecord] = []
    with gzip.open(path, "rb") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = orjson.loads(line)
            buffer.append(StagedRecord(row["kind"], row["id"], row["payload"],
                                       datetime.fromisoformat(row["retrieved_at"]), row.get("rev")))
            if row["kind"] == "player":
                players.append(row["id"])
            if len(buffer) >= batch:
                await store.upsert(buffer)
                await store.db.commit()
                buffer.clear()
    if buffer:
        await store.upsert(buffer)
        await store.db.commit()
    return players
