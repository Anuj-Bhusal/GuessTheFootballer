"""Public contact form."""

from __future__ import annotations

from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.schemas.common import APIModel

ContactTopic = Literal["general", "bug", "data", "account", "privacy", "other"]


class ContactIn(APIModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr = Field(max_length=320)
    topic: ContactTopic = "general"
    message: str = Field(min_length=10, max_length=4000)
    # Honeypot: hidden from people, often filled in by bots. Must stay empty.
    website: str | None = Field(default=None, max_length=200)

    @field_validator("name", "message")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value
