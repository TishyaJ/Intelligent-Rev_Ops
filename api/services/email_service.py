"""Explicit, safe outbound email delivery through Resend's HTTP API.

No recipient email is persisted. Delivery defaults to disabled and the caller
must explicitly invoke the delivery endpoint after a human approves a draft.
"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.models import Draft, OutboundMessage

_RESEND_API_URL = "https://api.resend.com/emails"
_VALID_MODES = {"disabled", "test", "live"}


class EmailDeliveryError(RuntimeError):
    """A configuration or provider error that should be returned to the reviewer."""


def _validate_recipient(recipient_email: str) -> None:
    mode = settings.email_delivery_mode.lower()
    if mode not in _VALID_MODES:
        raise EmailDeliveryError("EMAIL_DELIVERY_MODE must be disabled, test, or live.")
    if mode == "disabled":
        raise EmailDeliveryError("Email delivery is disabled by configuration.")
    if mode == "test" and (
        recipient_email.lower() not in settings.email_test_recipients_list
        and not recipient_email.lower().endswith("@resend.dev")
    ):
        raise EmailDeliveryError("Test mode only permits configured test recipients or @resend.dev.")
    if not settings.resend_api_key or not settings.email_from:
        raise EmailDeliveryError("RESEND_API_KEY and EMAIL_FROM must be configured.")


async def send_approved_draft(
    db: AsyncSession, draft: Draft, recipient_email: str
) -> OutboundMessage:
    """Send one approved draft exactly once, using the draft ID as an idempotency key."""
    if draft.status != "approved":
        raise EmailDeliveryError("Only approved drafts may be delivered.")
    _validate_recipient(recipient_email)

    result = await db.execute(select(OutboundMessage).where(OutboundMessage.draft_id == draft.id))
    message = result.scalar_one_or_none()
    if message and message.status == "sent":
        return message
    if message is None:
        message = OutboundMessage(draft_id=draft.id, provider="resend", status="pending")
        db.add(message)
        await db.flush()

    try:
        payload = {
            "from": settings.email_from,
            "to": [recipient_email],
            "subject": draft.subject,
            "text": draft.body,
        }
        headers = {
            "Authorization": f"Bearer {settings.resend_api_key}",
            "Idempotency-Key": f"revops-draft-{draft.id}",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(_RESEND_API_URL, json=payload, headers=headers)
            response.raise_for_status()
        message.status = "sent"
        message.provider_message_id = response.json().get("id")
        message.error_message = None
        message.sent_at = datetime.now(timezone.utc)
    except httpx.HTTPError as exc:
        message.status = "failed"
        message.error_message = str(exc)[:500]
        await db.commit()
        raise EmailDeliveryError("Email provider rejected the delivery request.") from exc

    await db.commit()
    return message
