"""Contact-form submissions: stored for the operator and optionally forwarded by e-mail."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.game.support import ContactMessage
from app.schemas.contact import ContactIn
from app.services.email_service import send_email

log = get_logger(__name__)


async def submit(db: AsyncSession, body: ContactIn, user_id: uuid.UUID | None) -> bool:
    """Store a message. Returns False when it was silently dropped as spam."""
    if body.website:
        # A filled honeypot means an automated submission: accept it without storing anything.
        log.info("contact_dropped_honeypot")
        return False
    message = ContactMessage(user_id=user_id, name=body.name, email=str(body.email), topic=body.topic,
                             message=body.message)
    db.add(message)
    await db.commit()
    # Never log the message content or the sender's address.
    log.info("contact_received", topic=body.topic, contact_id=str(message.id))

    inbox = get_settings().contact_inbox_email
    if inbox:
        await send_email(
            inbox,
            f"[Contact · {body.topic}] message from {body.name}",
            f"From: {body.name} <{body.email}>\nTopic: {body.topic}\nReference: {message.id}\n\n{body.message}\n",
        )
    return True
