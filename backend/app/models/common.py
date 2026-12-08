"""Small helpers shared by model modules."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import CheckConstraint


def check_in(column: str, values: Iterable[str], name: str | None = None, *, nullable: bool = True) -> CheckConstraint:
    """CHECK constraint restricting a text column to a fixed set of values.

    Text + CHECK is used instead of PostgreSQL ENUM types because enum alterations are
    awkward in migrations; the allowed values are still enforced by the database.
    """
    quoted = ", ".join(f"'{v}'" for v in values)
    expr = f"{column} IN ({quoted})"
    if nullable:
        expr = f"{column} IS NULL OR {expr}"
    return CheckConstraint(expr, name=name or f"{column}_allowed")
