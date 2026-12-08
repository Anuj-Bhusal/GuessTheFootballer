"""Clubs, national teams, competitions, leagues, seasons and trophies."""

from __future__ import annotations

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import FOOTBALL_SCHEMA, Base, TimestampMixin, uuid_pk
from app.models.common import check_in
from app.models.football.provenance import ProvenanceMixin

FS = FOOTBALL_SCHEMA

GENDERS = ("men", "women", "mixed")
COMPETITION_TYPES = (
    "domestic_league", "domestic_cup", "super_cup", "continental_club", "intercontinental_club",
    "international_national", "friendly", "other",
)
TEAM_LEVELS = ("senior", "olympic", "u23", "u21", "u20", "u19", "u18", "u17", "u16", "u15", "b", "other")


class Competition(TimestampMixin, Base):
    __tablename__ = "competitions"
    __table_args__ = (
        check_in("competition_type", COMPETITION_TYPES, nullable=False),
        check_in("gender", GENDERS),
        Index("ix_competitions_name", "name"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(255))
    competition_type: Mapped[str] = mapped_column(String(32), server_default="other")
    gender: Mapped[str | None] = mapped_column(String(8))
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.countries.id", ondelete="SET NULL"), index=True)
    confederation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.confederations.id", ondelete="SET NULL"))
    start_year: Mapped[int | None] = mapped_column(SmallInteger)
    end_year: Mapped[int | None] = mapped_column(SmallInteger)


class CompetitionName(Base):
    """Historical names of a competition (e.g. European Cup -> UEFA Champions League)."""

    __tablename__ = "competition_names"
    __table_args__ = (
        UniqueConstraint("competition_id", "name", "start_year", postgresql_nulls_not_distinct=True),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    competition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{FS}.competitions.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    start_year: Mapped[int | None] = mapped_column(SmallInteger)
    end_year: Mapped[int | None] = mapped_column(SmallInteger)


class League(TimestampMixin, Base):
    """A domestic league: a competition with a country and a pyramid tier."""

    __tablename__ = "leagues"
    __table_args__ = (
        CheckConstraint("tier IS NULL OR tier BETWEEN 1 AND 15", name="tier_range"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    competition_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(f"{FS}.competitions.id", ondelete="CASCADE"), unique=True)
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.countries.id", ondelete="SET NULL"), index=True)
    tier: Mapped[int | None] = mapped_column(SmallInteger)


class Club(TimestampMixin, Base):
    __tablename__ = "clubs"
    __table_args__ = (
        check_in("gender", GENDERS),
        Index("ix_clubs_name", "name"),
        Index("ix_clubs_normalized_name_trgm", "normalized_name", postgresql_using="gin",
              postgresql_ops={"normalized_name": "gin_trgm_ops"}),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255))
    short_name: Mapped[str | None] = mapped_column(String(128))
    gender: Mapped[str | None] = mapped_column(String(8))
    # The country the club is based in; NOT necessarily the country of its league
    # (e.g. AS Monaco: country Monaco, league Ligue 1 in France).
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.countries.id", ondelete="SET NULL"), index=True)
    founded_year: Mapped[int | None] = mapped_column(SmallInteger)
    dissolved_year: Mapped[int | None] = mapped_column(SmallInteger)


class ClubName(Base):
    """Historical / official names of a club with validity periods."""

    __tablename__ = "club_names"
    __table_args__ = (
        UniqueConstraint("club_id", "name", "start_year", postgresql_nulls_not_distinct=True),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.clubs.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    start_year: Mapped[int | None] = mapped_column(SmallInteger)
    end_year: Mapped[int | None] = mapped_column(SmallInteger)


class ClubLeague(ProvenanceMixin, Base):
    """League membership of a club over time. NULL years mean 'unknown', not 'always'."""

    __tablename__ = "club_leagues"
    __table_args__ = (
        UniqueConstraint("club_id", "league_id", "start_year", postgresql_nulls_not_distinct=True),
        CheckConstraint("end_year IS NULL OR start_year IS NULL OR end_year >= start_year", name="period_order"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    club_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.clubs.id", ondelete="CASCADE"), index=True)
    league_id: Mapped[uuid.UUID] = mapped_column(ForeignKey(f"{FS}.leagues.id", ondelete="CASCADE"), index=True)
    start_year: Mapped[int | None] = mapped_column(SmallInteger)
    end_year: Mapped[int | None] = mapped_column(SmallInteger)


class NationalTeam(TimestampMixin, Base):
    """A national representative team. Deliberately separate from clubs."""

    __tablename__ = "national_teams"
    __table_args__ = (
        check_in("team_level", TEAM_LEVELS, nullable=False),
        check_in("gender", GENDERS),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(255))
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.countries.id", ondelete="SET NULL"), index=True)
    team_level: Mapped[str] = mapped_column(String(8), server_default="senior")
    gender: Mapped[str | None] = mapped_column(String(8))


class Season(Base):
    __tablename__ = "seasons"
    __table_args__ = (
        CheckConstraint("end_year >= start_year", name="year_order"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    label: Mapped[str] = mapped_column(String(16), unique=True)  # "2014-15" or "2014"
    start_year: Mapped[int] = mapped_column(SmallInteger, index=True)
    end_year: Mapped[int] = mapped_column(SmallInteger)


class Trophy(TimestampMixin, Base):
    """A title or award. Individual awards (Ballon d'Or) are distinguished from team titles."""

    __tablename__ = "trophies"
    __table_args__ = (
        check_in("trophy_type", ["individual_award", "team_title", "other"], nullable=False),
        Index("ix_trophies_normalized_name_trgm", "normalized_name", postgresql_using="gin",
              postgresql_ops={"normalized_name": "gin_trgm_ops"}),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255))
    trophy_type: Mapped[str] = mapped_column(String(16), server_default="other")
    competition_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.competitions.id", ondelete="SET NULL"))
    description: Mapped[str | None] = mapped_column(Text)
    # Higher = more prestigious; used to weight honours similarity and pick question suggestions.
    prestige: Mapped[int] = mapped_column(SmallInteger, server_default="1")
