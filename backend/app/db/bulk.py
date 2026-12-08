"""Chunked bulk INSERT / UPDATE helpers (stay under PostgreSQL's bind-parameter limit)."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

MAX_PARAMS = 30000


def chunks(rows: Sequence[Any], size: int) -> Iterable[Sequence[Any]]:
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


async def bulk_insert(db: AsyncSession, model: Any, rows: list[dict], *, ignore_conflicts: bool = True) -> None:
    """Multi-row INSERT. All rows must have the same keys."""
    if not rows:
        return
    size = max(1, MAX_PARAMS // max(len(rows[0]), 1))
    for chunk in chunks(rows, size):
        stmt = pg_insert(model.__table__).values(list(chunk))
        if ignore_conflicts:
            stmt = stmt.on_conflict_do_nothing()
        await db.execute(stmt)


async def bulk_update(db: AsyncSession, model: Any, rows: list[dict]) -> None:
    """ORM bulk UPDATE by primary key: each dict must contain the primary key."""
    for chunk in chunks(rows, 1000):
        await db.execute(update(model), list(chunk))
