"""Staging layer: raw source records in ``football.source_records``.

Writes go through PostgreSQL COPY into a temporary table followed by one set-based upsert,
which scales to millions of records. A record whose payload hash is unchanged keeps its
status, so incremental re-imports only re-transform what actually changed.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

import orjson
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SourceRecord


@dataclass
class StagedRecord:
    entity_kind: str
    external_id: str
    payload: dict
    retrieved_at: datetime
    source_revision: str | None = None

    @property
    def payload_json(self) -> str:
        return orjson.dumps(self.payload, option=orjson.OPT_SORT_KEYS).decode()

    @property
    def payload_hash(self) -> str:
        return hashlib.sha256(self.payload_json.encode()).hexdigest()


class StagingStore:
    def __init__(self, db: AsyncSession, source_id: uuid.UUID, job_id: uuid.UUID | None) -> None:
        self.db = db
        self.source_id = source_id
        self.job_id = job_id

    async def upsert(self, records: Iterable[StagedRecord]) -> int:
        rows = [
            (r.entity_kind, r.external_id, r.payload_json, r.payload_hash, r.source_revision, r.retrieved_at)
            for r in records
        ]
        if not rows:
            return 0
        # SQLAlchemy's asyncpg adapter begins the server-side transaction lazily, on the first
        # statement it executes itself. Without this, the raw COPY below would run in autocommit
        # mode and ON COMMIT DELETE ROWS would empty the temp table before the upsert reads it.
        await self.db.execute(text("SELECT 1"))
        conn = await self.db.connection()
        raw = await conn.get_raw_connection()
        driver = raw.driver_connection  # asyncpg connection, same transaction as the session
        await driver.execute(
            "CREATE TEMP TABLE IF NOT EXISTS tmp_source_records ("
            " entity_kind text, external_id text, payload text, payload_hash text,"
            " source_revision text, retrieved_at timestamptz) ON COMMIT DELETE ROWS"
        )
        await driver.execute("TRUNCATE tmp_source_records")
        await driver.copy_records_to_table(
            "tmp_source_records", records=rows,
            columns=["entity_kind", "external_id", "payload", "payload_hash", "source_revision", "retrieved_at"],
        )
        await self.db.execute(
            text(
                """
                INSERT INTO football.source_records
                    (source_id, entity_kind, external_id, payload, payload_hash, source_revision, status,
                     retrieved_at, last_job_id)
                SELECT DISTINCT ON (entity_kind, external_id)
                       :source_id, entity_kind, external_id, payload::jsonb, payload_hash, source_revision,
                       'staged', retrieved_at, :job_id
                FROM tmp_source_records
                ORDER BY entity_kind, external_id, retrieved_at DESC
                ON CONFLICT (source_id, entity_kind, external_id) DO UPDATE SET
                    payload = EXCLUDED.payload,
                    source_revision = EXCLUDED.source_revision,
                    retrieved_at = EXCLUDED.retrieved_at,
                    last_job_id = EXCLUDED.last_job_id,
                    status = CASE WHEN football.source_records.payload_hash = EXCLUDED.payload_hash
                                  THEN football.source_records.status ELSE 'staged' END,
                    payload_hash = EXCLUDED.payload_hash,
                    updated_at = now()
                """
            ),
            {"source_id": self.source_id, "job_id": self.job_id},
        )
        return len(rows)

    async def fresh_ids(self, kind: str, ids: Iterable[str], max_age: timedelta | None) -> set[str]:
        """Ids already staged and retrieved within ``max_age`` (None = any age counts as fresh)."""
        id_list = list(ids)
        if not id_list:
            return set()
        stmt = select(SourceRecord.external_id).where(
            SourceRecord.source_id == self.source_id, SourceRecord.entity_kind == kind,
            SourceRecord.external_id.in_(id_list),
        )
        if max_age is not None:
            stmt = stmt.where(SourceRecord.retrieved_at >= datetime.now().astimezone() - max_age)
        return set((await self.db.execute(stmt)).scalars())

    async def revisions(self, kind: str, ids: Iterable[str]) -> dict[str, str | None]:
        id_list = list(ids)
        if not id_list:
            return {}
        rows = await self.db.execute(
            select(SourceRecord.external_id, SourceRecord.source_revision).where(
                SourceRecord.source_id == self.source_id, SourceRecord.entity_kind == kind,
                SourceRecord.external_id.in_(id_list))
        )
        return {r.external_id: r.source_revision for r in rows}

    async def load(self, kind: str, ids: Iterable[str] | None = None, *, statuses: tuple[str, ...] | None = None,
                   chunk: int = 5000) -> dict[str, tuple[uuid.UUID, dict, datetime]]:
        """Return {external_id: (record_id, payload, retrieved_at)}."""
        out: dict[str, tuple[uuid.UUID, dict, datetime]] = {}
        base = select(SourceRecord.id, SourceRecord.external_id, SourceRecord.payload, SourceRecord.retrieved_at).where(
            SourceRecord.source_id == self.source_id, SourceRecord.entity_kind == kind)
        if statuses:
            base = base.where(SourceRecord.status.in_(statuses))
        if ids is None:
            for row in await self.db.execute(base):
                out[row.external_id] = (row.id, row.payload, row.retrieved_at)
            return out
        id_list = list(dict.fromkeys(ids))
        for i in range(0, len(id_list), chunk):
            for row in await self.db.execute(base.where(SourceRecord.external_id.in_(id_list[i:i + chunk]))):
                out[row.external_id] = (row.id, row.payload, row.retrieved_at)
        return out

    async def all_ids(self, kind: str) -> list[str]:
        rows = await self.db.execute(select(SourceRecord.external_id).where(
            SourceRecord.source_id == self.source_id, SourceRecord.entity_kind == kind))
        return list(rows.scalars())

    async def mark(self, kind: str, ids: Iterable[str], status: str) -> None:
        id_list = list(ids)
        for i in range(0, len(id_list), 5000):
            await self.db.execute(
                update(SourceRecord)
                .where(SourceRecord.source_id == self.source_id, SourceRecord.entity_kind == kind,
                       SourceRecord.external_id.in_(id_list[i:i + 5000]))
                .values(status=status)
            )
