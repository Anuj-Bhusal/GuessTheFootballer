"""Footballers and their facts. All of this is private: never exposed as a browsable catalogue."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import FOOTBALL_SCHEMA, Base, TimestampMixin, uuid_pk
from app.models.common import check_in
from app.models.football.provenance import ProvenanceMixin

FS = FOOTBALL_SCHEMA

DATE_PRECISIONS = ("day", "month", "year", "decade")


class Player(TimestampMixin, Base):
    __tablename__ = "players"
    __table_args__ = (
        check_in("gender", ["male", "female", "non_binary"]),
        check_in("playing_status", ["active", "retired"]),
        check_in("preferred_foot", ["left", "right", "both"]),
        check_in("birth_date_precision", DATE_PRECISIONS),
        CheckConstraint("height_cm IS NULL OR height_cm BETWEEN 130 AND 230", name="height_range"),
        CheckConstraint("career_end_year IS NULL OR career_start_year IS NULL OR career_end_year >= career_start_year",
                        name="career_order"),
        # A player cannot be "active" and deceased at the same time.
        CheckConstraint("NOT (is_deceased IS TRUE AND playing_status = 'active')", name="deceased_not_active"),
        CheckConstraint("profile_completeness BETWEEN 0 AND 1", name="completeness_range"),
        Index("ix_players_normalized_name_trgm", "normalized_name", postgresql_using="gin",
              postgresql_ops={"normalized_name": "gin_trgm_ops"}),
        Index("ix_players_eligible_popularity", "is_game_eligible", "popularity_score"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    full_name: Mapped[str] = mapped_column(String(255))
    known_as: Mapped[str | None] = mapped_column(String(255))  # common name, e.g. "Ronaldinho"
    given_name: Mapped[str | None] = mapped_column(String(128))
    family_name: Mapped[str | None] = mapped_column(String(128))
    native_name: Mapped[str | None] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255))
    gender: Mapped[str | None] = mapped_column(String(16))

    date_of_birth: Mapped[date | None] = mapped_column(Date)
    birth_date_precision: Mapped[str | None] = mapped_column(String(8))
    birth_year: Mapped[int | None] = mapped_column(SmallInteger, index=True)
    birth_place: Mapped[str | None] = mapped_column(String(255))
    birth_country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.countries.id", ondelete="SET NULL"), index=True)
    # Deceased status is tracked independently of playing status. NULL = unknown.
    is_deceased: Mapped[bool | None] = mapped_column(Boolean)
    date_of_death: Mapped[date | None] = mapped_column(Date)
    death_year: Mapped[int | None] = mapped_column(SmallInteger)

    height_cm: Mapped[int | None] = mapped_column(SmallInteger)
    preferred_foot: Mapped[str | None] = mapped_column(String(8))
    # NULL = unknown. Never inferred from age alone.
    playing_status: Mapped[str | None] = mapped_column(String(16))
    career_start_year: Mapped[int | None] = mapped_column(SmallInteger)
    career_end_year: Mapped[int | None] = mapped_column(SmallInteger)

    description: Mapped[str | None] = mapped_column(Text)
    biography: Mapped[str | None] = mapped_column(Text)
    wikipedia_title: Mapped[str | None] = mapped_column(String(255))
    image_commons_file: Mapped[str | None] = mapped_column(String(512))
    image_license: Mapped[str | None] = mapped_column(String(128))
    image_attribution: Mapped[str | None] = mapped_column(Text)

    sitelinks_count: Mapped[int | None] = mapped_column(Integer)
    popularity_score: Mapped[float] = mapped_column(Float, server_default=text("0"))
    profile_completeness: Mapped[float] = mapped_column(Float, server_default=text("0"))
    is_game_eligible: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    primary_source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.data_sources.id", ondelete="SET NULL"))
    # Set when duplicate resolution merged this record into another one.
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.players.id", ondelete="SET NULL"), index=True)

    @property
    def display_name(self) -> str:
        return self.known_as or self.full_name


class PlayerAlias(ProvenanceMixin, Base):
    __tablename__ = "player_aliases"
    __table_args__ = (
        UniqueConstraint("player_id", "normalized_alias"),
        check_in("alias_type", ["label", "alias", "nickname", "full_name", "native_name", "known_as",
                                "transliteration", "given_family"], nullable=False),
        Index("ix_player_aliases_normalized_trgm", "normalized_alias", postgresql_using="gin",
              postgresql_ops={"normalized_alias": "gin_trgm_ops"}),
        Index("ix_player_aliases_normalized_btree", "normalized_alias"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(255))
    normalized_alias: Mapped[str] = mapped_column(String(255))
    alias_type: Mapped[str] = mapped_column(String(16), server_default="alias")
    language: Mapped[str | None] = mapped_column(String(16))


class PlayerNationality(ProvenanceMixin, Base):
    """Citizenship (Wikidata P27) and sporting nationality (P1532) are kept distinct."""

    __tablename__ = "player_nationalities"
    __table_args__ = (
        UniqueConstraint("player_id", "country_id", "nationality_type"),
        check_in("nationality_type", ["citizenship", "sporting"], nullable=False),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    country_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.countries.id", ondelete="CASCADE"), index=True)
    nationality_type: Mapped[str] = mapped_column(String(16), server_default="citizenship")


class PlayerPosition(ProvenanceMixin, Base):
    __tablename__ = "player_positions"
    __table_args__ = (
        UniqueConstraint("player_id", "position_id"),
        # At most one primary position per player.
        Index("uq_player_positions_primary", "player_id", unique=True, postgresql_where=text("is_primary")),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    position_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.positions.id", ondelete="CASCADE"), index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class PlayerClubHistory(ProvenanceMixin, Base):
    """One spell at a club. Repeated spells at the same club are separate rows."""

    __tablename__ = "player_club_history"
    __table_args__ = (
        # Years are part of the key: two year-precision spells at the same club have NULL dates.
        UniqueConstraint("player_id", "club_id", "start_year", "start_date", "end_year", "end_date", "is_loan",
                         name="uq_player_club_history_spell", postgresql_nulls_not_distinct=True),
        CheckConstraint("end_date IS NULL OR start_date IS NULL OR end_date >= start_date", name="date_order"),
        CheckConstraint("end_year IS NULL OR start_year IS NULL OR end_year >= start_year", name="year_order"),
        CheckConstraint("appearances IS NULL OR appearances >= 0", name="appearances_non_negative"),
        CheckConstraint("goals IS NULL OR goals >= 0", name="goals_non_negative"),
        check_in("start_precision", DATE_PRECISIONS),
        check_in("end_precision", DATE_PRECISIONS),
        Index("ix_player_club_history_club_years", "club_id", "start_year", "end_year"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    club_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.clubs.id", ondelete="CASCADE"))
    start_date: Mapped[date | None] = mapped_column(Date)
    start_precision: Mapped[str | None] = mapped_column(String(8))
    end_date: Mapped[date | None] = mapped_column(Date)
    end_precision: Mapped[str | None] = mapped_column(String(8))
    start_year: Mapped[int | None] = mapped_column(SmallInteger)
    end_year: Mapped[int | None] = mapped_column(SmallInteger)
    is_loan: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    is_youth: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    appearances: Mapped[int | None] = mapped_column(SmallInteger)
    goals: Mapped[int | None] = mapped_column(SmallInteger)


class PlayerNationalTeam(ProvenanceMixin, Base):
    __tablename__ = "player_national_teams"
    __table_args__ = (
        UniqueConstraint("player_id", "national_team_id", "start_year", postgresql_nulls_not_distinct=True),
        CheckConstraint("caps IS NULL OR caps >= 0", name="caps_non_negative"),
        CheckConstraint("goals IS NULL OR goals >= 0", name="goals_non_negative"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    national_team_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{FS}.national_teams.id", ondelete="CASCADE"), index=True)
    start_year: Mapped[int | None] = mapped_column(SmallInteger)
    end_year: Mapped[int | None] = mapped_column(SmallInteger)
    caps: Mapped[int | None] = mapped_column(SmallInteger)
    goals: Mapped[int | None] = mapped_column(SmallInteger)


class PlayerCompetitionHistory(ProvenanceMixin, Base):
    """Participation in a competition (independent of club history)."""

    __tablename__ = "player_competition_history"
    __table_args__ = (
        UniqueConstraint("player_id", "competition_id", "season_id", "club_id", "national_team_id",
                         name="uq_player_competition_history_entry", postgresql_nulls_not_distinct=True),
        CheckConstraint("num_nonnulls(club_id, national_team_id) <= 1", name="single_team"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    competition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{FS}.competitions.id", ondelete="CASCADE"), index=True)
    season_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{FS}.seasons.id", ondelete="SET NULL"))
    club_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{FS}.clubs.id", ondelete="SET NULL"))
    national_team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.national_teams.id", ondelete="SET NULL"))
    appearances: Mapped[int | None] = mapped_column(SmallInteger)
    goals: Mapped[int | None] = mapped_column(SmallInteger)


class PlayerTrophy(ProvenanceMixin, Base):
    """A trophy/award the *player* is recorded as having received.

    Never inferred from a club's honours list.
    """

    __tablename__ = "player_trophies"
    __table_args__ = (
        UniqueConstraint("player_id", "trophy_id", "year", postgresql_nulls_not_distinct=True),
        CheckConstraint("num_nonnulls(club_id, national_team_id) <= 1", name="single_team"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    trophy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.trophies.id", ondelete="CASCADE"), index=True)
    year: Mapped[int | None] = mapped_column(SmallInteger)
    season_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{FS}.seasons.id", ondelete="SET NULL"))
    club_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{FS}.clubs.id", ondelete="SET NULL"))
    national_team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.national_teams.id", ondelete="SET NULL"))


class PlayerFieldProvenance(Base):
    """Provenance for scalar player attributes (date of birth, height, playing status, ...)."""

    __tablename__ = "player_field_provenance"
    __table_args__ = (
        UniqueConstraint("player_id", "field_name", "source_id"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), index=True)
    field_name: Mapped[str] = mapped_column(String(64))
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.data_sources.id", ondelete="RESTRICT"))
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.source_records.id", ondelete="SET NULL"))
    value_repr: Mapped[str | None] = mapped_column(Text)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[float] = mapped_column(Float, server_default=text("1.0"))


class PlayerMergeCandidate(Base):
    """Possible duplicate identities flagged by entity resolution for review."""

    __tablename__ = "player_merge_candidates"
    __table_args__ = (
        UniqueConstraint("player_a_id", "player_b_id"),
        CheckConstraint("player_a_id < player_b_id", name="ordered_pair"),
        check_in("status", ["pending", "merged", "rejected"], nullable=False),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    player_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"))
    player_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.players.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlayerFeatures(Base):
    """Denormalised, precomputed view of a player used by the game engines.

    Rebuilt by ``ingestion.features`` after every import; never edited by hand.
    """

    __tablename__ = "player_features"
    __table_args__ = {"schema": FS}

    player_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{FS}.players.id", ondelete="CASCADE"), primary_key=True)
    nationality_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), server_default=text("'{}'"))
    continent_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), server_default=text("'{}'"))
    confederation_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), server_default=text("'{}'"))
    position_codes: Mapped[list[str]] = mapped_column(ARRAY(String(8)), server_default=text("'{}'"))
    primary_position: Mapped[str | None] = mapped_column(String(8))
    position_categories: Mapped[list[str]] = mapped_column(ARRAY(String(16)), server_default=text("'{}'"))
    club_years: Mapped[dict[str, float]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    league_years: Mapped[dict[str, float]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    league_country_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), server_default=text("'{}'"))
    trophy_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), server_default=text("'{}'"))
    senior_national_team_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), server_default=text("'{}'"))
    international_caps: Mapped[int | None] = mapped_column(Integer)
    career_start_year: Mapped[int | None] = mapped_column(SmallInteger)
    career_end_year: Mapped[int | None] = mapped_column(SmallInteger)
    # Fraction of the known career span covered by recorded club spells (0..1).
    club_history_coverage: Mapped[float | None] = mapped_column(Float)
    popularity_percentile: Mapped[float] = mapped_column(Float, server_default=text("0"))
    difficulty_tiers: Mapped[list[str]] = mapped_column(ARRAY(String(8)), server_default=text("'{}'"))
    extra: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __mapper_args__ = {"eager_defaults": False}


Index("ix_player_features_tiers", PlayerFeatures.difficulty_tiers, postgresql_using="gin")
