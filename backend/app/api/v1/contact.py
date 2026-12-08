"""Public contact form endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.models.game.users import User
from app.schemas.common import Message
from app.schemas.contact import ContactIn
from app.security.deps import get_current_user_optional
from app.services import contact_service

router = APIRouter(prefix="/contact", tags=["contact"])


@router.post("", response_model=Message, status_code=status.HTTP_202_ACCEPTED,
             dependencies=[Depends(rate_limit("contact", 5, 3600))])
async def contact(body: ContactIn, user: User | None = Depends(get_current_user_optional),
                  db: AsyncSession = Depends(get_db)) -> Message:
    await contact_service.submit(db, body, user.id if user else None)
    # Same response whether or not the message was kept, so bots learn nothing.
    return Message(message="Thanks! Your message has been received.")
