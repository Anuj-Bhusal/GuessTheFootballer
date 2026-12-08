"""guest accounts and Google sign-in identities

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-08
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_guest", sa.Boolean(), server_default=sa.text("false"), nullable=False),
                  schema="game")
    op.alter_column("users", "email", existing_type=sa.String(320), nullable=True, schema="game")
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=True, schema="game")
    op.create_check_constraint(op.f("ck_users_account_has_email"), "users", "is_guest OR email IS NOT NULL",
                               schema="game")
    op.create_check_constraint(op.f("ck_users_guest_has_no_credentials"), "users",
                               "NOT is_guest OR (email IS NULL AND password_hash IS NULL)", schema="game")
    op.create_index("ix_users_guest_created", "users", ["created_at"], schema="game",
                    postgresql_where=sa.text("is_guest"))

    op.create_table(
        "oauth_identities",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("provider IN ('google')", name=op.f("ck_oauth_identities_provider_allowed")),
        sa.ForeignKeyConstraint(["user_id"], ["game.users.id"], ondelete="CASCADE",
                                name=op.f("fk_oauth_identities_user_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_oauth_identities")),
        sa.UniqueConstraint("provider", "subject", name=op.f("uq_oauth_identities_provider_subject")),
        sa.UniqueConstraint("user_id", "provider", name=op.f("uq_oauth_identities_user_id_provider")),
        schema="game",
    )
    op.create_index(op.f("ix_game_oauth_identities_user_id"), "oauth_identities", ["user_id"], schema="game")


def downgrade() -> None:
    op.drop_index(op.f("ix_game_oauth_identities_user_id"), table_name="oauth_identities", schema="game")
    op.drop_table("oauth_identities", schema="game")
    # Guests and password-less accounts cannot be represented by the old schema.
    op.execute("DELETE FROM game.users WHERE is_guest OR email IS NULL OR password_hash IS NULL")
    op.drop_index("ix_users_guest_created", table_name="users", schema="game")
    op.drop_constraint(op.f("ck_users_guest_has_no_credentials"), "users", schema="game")
    op.drop_constraint(op.f("ck_users_account_has_email"), "users", schema="game")
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=False, schema="game")
    op.alter_column("users", "email", existing_type=sa.String(320), nullable=False, schema="game")
    op.drop_column("users", "is_guest", schema="game")
