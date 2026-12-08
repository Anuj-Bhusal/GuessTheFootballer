"""Messages sent through the public contact form."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import GAME_SCHEMA, Base, uuid_pk
from app.models.common import check_in

GS = GAME_SCHEMA
CONTACT_TOPICS = ("general", "bug", "data", "account", "privacy", "other")


class ContactMessage(Base):
    __tablename__ = "contact_messages"
    __table_args__ = (
        check_in("topic", CONTACT_TOPICS, nullable=False),
        check_in("status", ["new", "read", "closed"], nullable=False),
        Index("ix_contact_messages_created", "created_at"),
        {"schema": GS},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Set when the sender was signed in; kept if the account is later deleted.
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(f"{GS}.users.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(320))
    topic: Mapped[str] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="new")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
