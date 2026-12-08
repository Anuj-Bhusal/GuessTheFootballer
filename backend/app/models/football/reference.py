"""Geography and position reference data."""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Index, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import FOOTBALL_SCHEMA, Base, TimestampMixin, uuid_pk
from app.models.common import check_in

FS = FOOTBALL_SCHEMA

POSITION_CATEGORIES = ("goalkeeper", "defender", "midfielder", "forward")


class Continent(Base):
    __tablename__ = "continents"
    __table_args__ = {"schema": FS}

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(2), unique=True)  # AF AS EU NA SA OC AN
    name: Mapped[str] = mapped_column(String(64), unique=True)


class Confederation(Base):
    __tablename__ = "confederations"
    __table_args__ = {"schema": FS}

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(16), unique=True)  # UEFA, CONMEBOL, ...
    name: Mapped[str] = mapped_column(String(128))
    continent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{FS}.continents.id", ondelete="SET NULL"))


class Country(TimestampMixin, Base):
    """A country or football nation.

    Includes historical states (Soviet Union, Yugoslavia, West Germany) and the UK home
    nations (England, Scotland, ...), which compete separately in football.
    """

    __tablename__ = "countries"
    __table_args__ = (
        check_in("kind", ["sovereign", "home_nation", "historical", "territory", "other"], nullable=False),
        Index("ix_countries_name", "name"),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(128))
    demonym: Mapped[str | None] = mapped_column(String(128))
    iso2: Mapped[str | None] = mapped_column(String(2), unique=True)  # NULL for historical states etc.
    iso3: Mapped[str | None] = mapped_column(String(3), unique=True)
    kind: Mapped[str] = mapped_column(String(16), server_default="sovereign")
    continent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.continents.id", ondelete="SET NULL"), index=True)
    confederation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(f"{FS}.confederations.id", ondelete="SET NULL"), index=True)
    dissolved_year: Mapped[int | None] = mapped_column(SmallInteger)

    continent: Mapped[Continent | None] = relationship(lazy="raise")
    confederation: Mapped[Confederation | None] = relationship(lazy="raise")


class Position(Base):
    """Hierarchical playing positions, e.g. CB -> DF (defender) category."""

    __tablename__ = "positions"
    __table_args__ = (
        check_in("category", POSITION_CATEGORIES, nullable=False),
        {"schema": FS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(8), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(16))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{FS}.positions.id", ondelete="SET NULL"))
    is_generic: Mapped[bool] = mapped_column(Boolean, server_default="false")
    sort_order: Mapped[int] = mapped_column(SmallInteger, server_default="0")
