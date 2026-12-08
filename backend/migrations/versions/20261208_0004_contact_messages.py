"""contact form messages

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-08
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "contact_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  nullable=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("topic", sa.String(16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="new"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("topic IN ('general', 'bug', 'data', 'account', 'privacy', 'other')",
                           name=op.f("ck_contact_messages_topic_allowed")),
        sa.CheckConstraint("status IN ('new', 'read', 'closed')", name=op.f("ck_contact_messages_status_allowed")),
        sa.ForeignKeyConstraint(["user_id"], ["game.users.id"], ondelete="SET NULL",
                                name=op.f("fk_contact_messages_user_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contact_messages")),
        schema="game",
    )
    op.create_index("ix_contact_messages_created", "contact_messages", ["created_at"], schema="game")


def downgrade() -> None:
    op.drop_index("ix_contact_messages_created", table_name="contact_messages", schema="game")
    op.drop_table("contact_messages", schema="game")
