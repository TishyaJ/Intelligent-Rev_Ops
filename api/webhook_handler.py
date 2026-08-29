"""
Webhook Handler — Async Inbound Signal Receiver

Receives events from CRM / product analytics and persists them to the database.
Each event runs through: NER anonymization → NLI intent classification → DB write.

The CrewAI orchestrator is called here in the background task (Phase 3).
For now, we persist the event record and mark it completed.
"""

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from api.core.config import settings
from api.core.database import get_db
from api.core.models import Event

router = APIRouter()


# ── Request schema ────────────────────────────────────────────────────────────

class WebhookEvent(BaseModel):
    event_type: str           # e.g. "feature_usage_dropped", "champion_inactive"
    account_id: int
    account_name: str
    cmrr: Optional[float] = 0
    days_since_login: Optional[int] = 0
    signal_value: Optional[float] = None
    raw_email_text: Optional[str] = None  # Triggers NER + NLI if present


def _safe_event_payload(event: WebhookEvent) -> str:
    """Serialize diagnostic metadata without retaining customer message content."""
    import json

    return json.dumps({
        "account_id": event.account_id,
        "account_name": event.account_name,
        "cmrr": event.cmrr,
        "days_since_login": event.days_since_login,
        "signal_value": event.signal_value,
        "contains_email_text": bool(event.raw_email_text),
    })


# ── Background processing ─────────────────────────────────────────────────────

async def _process_event(event_payload: WebhookEvent, event_id: int) -> None:
    """
    Background task: NER anonymization → NLI intent classification → DB update.

    Uses a fresh DB session (not the request session, which is already closed).
    """
    from api.core.database import AsyncSessionLocal
    from models.ner_extractor import anonymize, get_status as ner_status
    from models.sentiment_nli import classify_intent, map_to_signal

    async with AsyncSessionLocal() as session:
        # Fetch the event we just created
        result = await session.execute(select(Event).where(Event.id == event_id))
        event_record = result.scalar_one_or_none()
        if not event_record:
            return

        event_record.status = "processing"
        await session.commit()

        signal: str
        if event_payload.raw_email_text:
            # Step 1 — PII anonymization (runs locally, nothing leaves network)
            clean_text, entities = anonymize(event_payload.raw_email_text)
            event_record.entities_masked = len(entities)
            event_record.ner_backend = ner_status()["backend"]

            # Step 2 — Zero-shot NLI intent classification on anonymized text
            classification = classify_intent(clean_text)
            signal = map_to_signal(classification["dominant_signal"])
            event_record.nli_backend = classification["backend"]
        else:
            # Map event_type directly to internal signal taxonomy
            _signal_map = {
                "feature_usage_dropped": "usage_drop",
                "champion_inactive":     "champion",
                "competitor_mention":    "competitor",
                "payment_overdue":       "payment",
            }
            signal = _signal_map.get(event_payload.event_type, "usage_drop")

        event_record.signal = signal
        event_record.status = "completed"
        await session.commit()

        # Phase 3: trigger CrewAI orchestrator here after draft generation is wired.


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/event")
async def receive_event(
    event: WebhookEvent,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Generic event receiver.
    Persists the event immediately (status=received), then kicks off
    NER → NLI processing in a background task.
    """
    new_event = Event(
        event_type=event.event_type,
        signal=None,           # filled in by background task after NLI
        status="received",
        raw_payload=_safe_event_payload(event),
    )
    db.add(new_event)
    await db.flush()          # Get the auto-generated ID before committing
    event_id = new_event.id
    await db.commit()

    background_tasks.add_task(_process_event, event, event_id)

    return {
        "status": "accepted",
        "event_id": event_id,
        "message": f"Event '{event.event_type}' for '{event.account_name}' queued.",
        "pipeline": "NER → NLI → Orchestrator → HITL",
    }


@router.post("/champion_inactive")
async def champion_inactive(
    account_id: int,
    account_name: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Champion departure shortcut — triggers Champion Leaves recovery framework."""
    evt = WebhookEvent(
        event_type="champion_inactive",
        account_id=account_id,
        account_name=account_name,
    )
    new_event = Event(event_type="champion_inactive", signal="champion", status="received")
    db.add(new_event)
    await db.flush()
    event_id = new_event.id
    await db.commit()

    background_tasks.add_task(_process_event, evt, event_id)
    return {"status": "accepted", "event_id": event_id, "signal": "champion"}


@router.post("/usage_dropped")
async def usage_dropped(
    account_id: int,
    account_name: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Usage drop shortcut — triggers Empathy Labeling recovery framework."""
    evt = WebhookEvent(
        event_type="feature_usage_dropped",
        account_id=account_id,
        account_name=account_name,
    )
    new_event = Event(event_type="feature_usage_dropped", signal="usage_drop", status="received")
    db.add(new_event)
    await db.flush()
    event_id = new_event.id
    await db.commit()

    background_tasks.add_task(_process_event, evt, event_id)
    return {"status": "accepted", "event_id": event_id, "signal": "usage_drop"}


@router.get("/events")
async def get_event_log(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """
    Returns the last N events from the database (default 50).
    This replaces the old in-memory list — events now survive server restarts.
    """
    result = await db.execute(
        select(Event).order_by(Event.received_at.desc()).limit(limit)
    )
    events = result.scalars().all()

    return {
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "signal": e.signal,
                "status": e.status,
                "entities_masked": e.entities_masked,
                "ner_backend": e.ner_backend,
                "nli_backend": e.nli_backend,
                "received_at": e.received_at.isoformat() if e.received_at else None,
            }
            for e in events
        ]
    }


@router.post("/hubspot")
async def hubspot_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hubspot_signature_v3: Optional[str] = Header(None, alias="X-HubSpot-Signature-v3"),
    x_hubspot_signature: Optional[str] = Header(None, alias="X-HubSpot-Signature"),
    x_hubspot_signature_version: Optional[str] = Header(None, alias="X-HubSpot-Signature-Version"),
    x_hubspot_request_timestamp: Optional[str] = Header(None, alias="X-HubSpot-Request-Timestamp"),
    db: AsyncSession = Depends(get_db),
):
    """
    Inbound webhook receiver for HubSpot CRM events.
    Verifies HMAC SHA-256 signature when secret is configured, normalizes payload,
    persists the event, and triggers background processing.
    """
    import json
    from api.services.hubspot_service import verify_hubspot_signature, parse_hubspot_payload

    body_bytes = await request.body()
    sig = x_hubspot_signature_v3 or x_hubspot_signature or ""
    signature_version = "v3" if x_hubspot_signature_v3 else (x_hubspot_signature_version or "v1")
    client_secret = getattr(settings, "hubspot_client_secret", "") or ""

    if client_secret and not verify_hubspot_signature(
        request_body=body_bytes,
        signature=sig,
        client_secret=client_secret,
        timestamp=x_hubspot_request_timestamp or "",
        url=str(request.url),
        method=request.method,
        signature_version=signature_version,
    ):
        raise HTTPException(status_code=401, detail="Invalid HubSpot signature.")

    try:
        raw_json = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
    except Exception:
        raw_json = {}

    parsed = parse_hubspot_payload(raw_json)
    evt = WebhookEvent(**parsed)

    new_event = Event(
        event_type=evt.event_type,
        signal=None,
        status="received",
        # Never persist raw_email_text. It may contain customer PII and is only
        # retained in memory long enough for local masking and classification.
        raw_payload=_safe_event_payload(evt),
    )
    db.add(new_event)
    await db.flush()
    event_id = new_event.id
    await db.commit()

    background_tasks.add_task(_process_event, evt, event_id)

    return {
        "status": "accepted",
        "event_id": event_id,
        "source": "hubspot_crm",
        "account_name": evt.account_name,
        "message": f"HubSpot signal for '{evt.account_name}' queued.",
    }
