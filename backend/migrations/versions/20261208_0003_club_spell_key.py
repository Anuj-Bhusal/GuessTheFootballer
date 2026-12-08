"""widen player_club_history uniqueness to include start/end years

Two spells at the same club recorded with year precision both have NULL dates, so a key on
dates alone would wrongly treat them as duplicates.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-08
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_player_club_history_spell", "player_club_history", schema="football", type_="unique")
    op.create_unique_constraint(
        "uq_player_club_history_spell", "player_club_history",
        ["player_id", "club_id", "start_year", "start_date", "end_year", "end_date", "is_loan"],
        schema="football", postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    op.drop_constraint("uq_player_club_history_spell", "player_club_history", schema="football", type_="unique")
    op.create_unique_constraint(
        "uq_player_club_history_spell", "player_club_history",
        ["player_id", "club_id", "start_date", "end_date", "is_loan"],
        schema="football", postgresql_nulls_not_distinct=True,
    )
