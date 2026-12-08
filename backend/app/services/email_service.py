"""Transactional e-mail: SMTP (Mailpit locally, any provider) or an HTTPS e-mail API.

Some free hosts (Render's free plan) block outbound SMTP ports, so Brevo's and Resend's
HTTPS APIs are supported too (``EMAIL_PROVIDER`` + ``EMAIL_API_KEY``).
"""

from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import parseaddr

import aiosmtplib
import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass
class OutgoingEmail:
    to: str
    subject: str
    body: str


# In the test environment messages are captured here instead of being sent.
test_outbox: list[OutgoingEmail] = []


async def send_email(to: str, subject: str, body: str) -> bool:
    settings = get_settings()
    if settings.environment == "test":
        test_outbox.append(OutgoingEmail(to=to, subject=subject, body=body))
        return True
    if settings.email_provider != "smtp":
        return await _send_via_api(to, subject, body)
    if not settings.smtp_host:
        # Never log the body: it may contain single-use tokens.
        log.warning("email_not_sent_smtp_unconfigured", subject=subject)
        return False

    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
            use_tls=settings.smtp_use_tls,
            start_tls=settings.smtp_starttls,
            timeout=15,
        )
        log.info("email_sent", subject=subject)
        return True
    except Exception as exc:  # noqa: BLE001 - e-mail failure must not break the request
        log.error("email_send_failed", subject=subject, error_type=type(exc).__name__)
        return False


def api_request(provider: str, api_key: str, sender: str, to: str, subject: str, body: str) -> tuple[str, dict, dict]:
    """URL, headers and JSON body for one plain-text message through an e-mail API."""
    name, address = parseaddr(sender)
    if provider == "brevo":
        return ("https://api.brevo.com/v3/smtp/email",
                {"api-key": api_key, "accept": "application/json"},
                {"sender": {"name": name or "Guess the Footballer", "email": address}, "to": [{"email": to}],
                 "subject": subject, "textContent": body})
    if provider == "resend":
        return ("https://api.resend.com/emails",
                {"Authorization": f"Bearer {api_key}"},
                {"from": sender, "to": [to], "subject": subject, "text": body})
    raise ValueError(f"unknown e-mail provider {provider!r}")


async def _send_via_api(to: str, subject: str, body: str) -> bool:
    settings = get_settings()
    if settings.email_api_key is None:
        log.warning("email_not_sent_api_key_missing", provider=settings.email_provider, subject=subject)
        return False
    url, headers, payload = api_request(settings.email_provider, settings.email_api_key.get_secret_value(),
                                        settings.email_from, to, subject, body)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        log.error("email_send_failed", provider=settings.email_provider, subject=subject,
                  error_type=type(exc).__name__)
        return False
    if response.status_code >= 300:
        # The response body can quote the request (recipient, links with tokens): log the status only.
        log.error("email_send_failed", provider=settings.email_provider, subject=subject,
                  status=response.status_code)
        return False
    log.info("email_sent", provider=settings.email_provider, subject=subject)
    return True


async def send_verification_email(to: str, token: str) -> None:
    link = f"{get_settings().frontend_url}/verify-email?token={token}"
    await send_email(
        to,
        "Confirm your Guess the Footballer account",
        f"Welcome to Guess the Footballer!\n\nConfirm your e-mail address by opening this link:\n{link}\n\n"
        "If you did not create an account, you can ignore this message.",
    )


async def send_password_reset_email(to: str, token: str) -> None:
    settings = get_settings()
    link = f"{settings.frontend_url}/reset-password?token={token}"
    await send_email(
        to,
        "Reset your Guess the Footballer password",
        f"Someone requested a password reset for your account.\n\nReset it here (valid for "
        f"{settings.password_reset_ttl_minutes} minutes):\n{link}\n\n"
        "If this was not you, ignore this message: your password has not changed.",
    )
