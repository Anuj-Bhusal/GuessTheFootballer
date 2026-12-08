"""Ingestion job bookkeeping: status, checkpoints, heartbeats and recorded errors."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models import DataSource, IngestionError, IngestionJob

log = get_logger("ingestion.job")


async def get_source(db: AsyncSession, code: str) -> DataSource:
    source = (await db.execute(select(DataSource).where(DataSource.code == code))).scalar_one_or_none()
    if source is None:
        raise RuntimeError(f"data source {code!r} missing: run `alembic upgrade head` first")
    return source


class JobTracker:
    def __init__(self, db: AsyncSession, job: IngestionJob) -> None:
        self.db = db
        self.job = job
        self.error_counts: dict[str, int] = {}

    @property
    def id(self) -> uuid.UUID:
        return self.job.id

    @classmethod
    async def start(cls, db: AsyncSession, source_code: str, job_type: str, parameters: dict[str, Any]) -> JobTracker:
        source = await get_source(db, source_code)
        job = IngestionJob(source_id=source.id, job_type=job_type, status="running", parameters=parameters,
                           checkpoint={}, stats={}, heartbeat_at=datetime.now(UTC))
        db.add(job)
        await db.commit()
        log.info("job_started", job_id=str(job.id), job_type=job_type)
        return cls(db, job)

    @classmethod
    async def resume(cls, db: AsyncSession, job_id: uuid.UUID) -> JobTracker:
        job = await db.get(IngestionJob, job_id)
        if job is None:
            raise RuntimeError(f"ingestion job {job_id} not found")
        if job.status == "succeeded":
            raise RuntimeError("job already succeeded; start a new one")
        job.status = "running"
        job.error_message = None
        job.heartbeat_at = datetime.now(UTC)
        await db.commit()
        log.info("job_resumed", job_id=str(job.id), checkpoint_keys=list(job.checkpoint or {}))
        return cls(db, job)

    def done(self, stage: str) -> bool:
        return stage in (self.job.checkpoint or {}).get("completed_stages", [])

    async def checkpoint(self, **values: Any) -> None:
        self.job.checkpoint = {**(self.job.checkpoint or {}), **values}
        self.job.heartbeat_at = datetime.now(UTC)
        await self.db.commit()

    async def complete_stage(self, stage: str, **values: Any) -> None:
        stages = list((self.job.checkpoint or {}).get("completed_stages", []))
        if stage not in stages:
            stages.append(stage)
        await self.checkpoint(completed_stages=stages, **values)
        log.info("stage_completed", job_id=str(self.job.id), stage=stage)

    async def record_issues(self, stage: str, issues: list[tuple[str | None, str, str, str]]) -> None:
        """issues: (record_ref, severity, code, message)."""
        if not issues:
            return
        rows = [{"job_id": self.job.id, "stage": stage, "record_ref": ref, "severity": sev, "code": code,
                 "message": msg[:2000]} for ref, sev, code, msg in issues]
        for i in range(0, len(rows), 2000):
            await self.db.execute(insert(IngestionError), rows[i:i + 2000])
        for _, _, code, _ in issues:
            self.error_counts[code] = self.error_counts.get(code, 0) + 1

    async def add_stats(self, **values: Any) -> None:
        self.job.stats = {**(self.job.stats or {}), **values}
        await self.db.commit()

    async def finish(self, status: str = "succeeded", error: str | None = None) -> None:
        # After a rollback the ORM object is expired; reload it (async-safe) before updating.
        await self.db.refresh(self.job)
        self.job.status = status
        self.job.error_message = error
        self.job.finished_at = datetime.now(UTC)
        self.job.stats = {**(self.job.stats or {}), "issue_counts": self.error_counts}
        await self.db.commit()
        log.info("job_finished", job_id=str(self.job.id), status=status)
