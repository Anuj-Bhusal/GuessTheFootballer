"""Data sources, raw staging records, ingestion jobs and external identifiers."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import FOOTBALL_SCHEMA, Base, TimestampMixin, uuid_pk
from app.models.common import check_in

FS = FOOTBALL_SCHEMA

EXTERNAL_ENTITY_COLUMNS: dict[str, str] = {
    "player": "player_id",
    "club": "club_id",
    "country": "country_id",
    "competition": "competition_id",
    "national_team": "national_team_id",
    "trophy": "trophy_id",
    "position": "position_id",
    "continent": "continent_id",
    "confederation": "confederation_id",
}


class DataSource(TimestampMixin, Base):
    __tablename__ = "data_sources"
    __table_args__ = {"schema": FS}

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    url: Mapped[str | None] = mapped_column(Text)
    license: Mapped[str | None] = mapped_column(String(128))
    attribution: Mapped[str | None] = mapped_column(Text)


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        check_in("status", ["pending", "running", "succeeded", "failed", "cancelled"], nullable=False),
        Index("ix_ingestion_jobs_source_started", "source_id", "started_at"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.data_sources.id", ondelete="RESTRICT"))
    job_type: Mapped[str] = mapped_column(String(64))  # e.g. wikidata_api, wikidata_dump, snapshot, features
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IngestionError(Base):
    __tablename__ = "ingestion_errors"
    __table_args__ = (
        check_in("severity", ["warning", "error"], nullable=False),
        {"schema": FS},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.ingestion_jobs.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(32))  # extract | transform | validate | load | resolve
    severity: Mapped[str] = mapped_column(String(8), server_default="error")
    record_ref: Mapped[str | None] = mapped_column(String(128))
    code: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SourceRecord(Base):
    """Raw (lightly trimmed) payload exactly as retrieved from a source: the staging layer."""

    __tablename__ = "source_records"
    __table_args__ = (
        UniqueConstraint("source_id", "entity_kind", "external_id"),
        check_in("status", ["staged", "transformed", "loaded", "rejected", "skipped"], nullable=False),
        Index("ix_source_records_status", "source_id", "status"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.data_sources.id", ondelete="RESTRICT"))
    entity_kind: Mapped[str] = mapped_column(String(32))  # player | club | country | place | ... (raw kind)
    external_id: Mapped[str] = mapped_column(String(128))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    payload_hash: Mapped[str] = mapped_column(String(64))
    source_revision: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), server_default="staged")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.ingestion_jobs.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


class ExternalId(Base):
    """Maps a source identifier (e.g. a Wikidata QID) to exactly one internal entity.

    Uses an *exclusive arc*: one nullable FK column per entity type plus CHECK constraints
    guaranteeing that exactly one is set and that it agrees with ``entity_type``. This keeps
    real referential integrity, unlike a generic ``(entity_type, entity_id)`` pair.
    """

    __tablename__ = "external_ids"
    __table_args__ = (
        UniqueConstraint("source_id", "entity_type", "external_id"),
        check_in("entity_type", list(EXTERNAL_ENTITY_COLUMNS), nullable=False),
        CheckConstraint(
            "num_nonnulls(" + ", ".join(EXTERNAL_ENTITY_COLUMNS.values()) + ") = 1", name="exactly_one_entity"
        ),
        CheckConstraint(
            " AND ".join(f"((entity_type = '{t}') = ({c} IS NOT NULL))" for t, c in EXTERNAL_ENTITY_COLUMNS.items()),
            name="entity_type_matches_column",
        ),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.data_sources.id", ondelete="RESTRICT"))
    entity_type: Mapped[str] = mapped_column(String(32))
    external_id: Mapped[str] = mapped_column(String(128))
    url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    player_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    club_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{FS}.clubs.id", ondelete="CASCADE"), index=True)
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.countries.id", ondelete="CASCADE"), index=True)
    competition_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.competitions.id", ondelete="CASCADE"), index=True)
    national_team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.national_teams.id", ondelete="CASCADE"), index=True)
    trophy_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.trophies.id", ondelete="CASCADE"), index=True)
    position_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.positions.id", ondelete="CASCADE"), index=True)
    continent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.continents.id", ondelete="CASCADE"), index=True)
    confederation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.confederations.id", ondelete="CASCADE"), index=True)


class ProvenanceMixin:
    """Fact-level provenance: every fact row records which source asserted it and when."""

    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey(f"{FS}.data_sources.id", ondelete="RESTRICT"), index=True
    )
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey(f"{FS}.source_records.id", ondelete="SET NULL"), index=True
    )
    source_statement_id: Mapped[str | None] = mapped_column(String(128))
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2), server_default=text("1.00"))


__all__ = [
    "EXTERNAL_ENTITY_COLUMNS",
    "DataSource",
    "ExternalId",
    "IngestionError",
    "IngestionJob",
    "ProvenanceMixin",
    "SourceRecord",
]
