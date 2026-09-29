"""
Webhook Handler — Async Inbound Signal Receiver

Receives events from CRM / product analytics and persists them to the database.
Each event runs through: local NER anonymization → NLI intent classification →
CrewAI Flow orchestration → persisted pending draft. Human review and delivery
remain separate API actions.
"""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.core.database import get_db
from api.core.models import Account, Draft, Event

router = APIRouter()
logger = logging.getLogger(__name__)


# ── Request schema ────────────────────────────────────────────────────────────

class WebhookEvent(BaseModel):
    event_type: str           # e.g. "feature_usage_dropped", "champion_inactive"
    account_id: int
    account_name: str
    cmrr: float | None = 0
    days_since_login: int | None = 0
    signal_value: float | None = None
    raw_email_text: str | None = None  # Triggers NER + NLI if present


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
    Background task: NER anonymization → NLI → CrewAI Flow → pending draft.

    Uses a fresh DB session (not the request session, which is already closed).
    """
    from agents.orchestrator import RevenueRecoveryFlow
    from api.core.database import AsyncSessionLocal
    from models.ner_extractor import anonymize
    from models.ner_extractor import get_status as ner_status
    from models.sentiment_nli import classify_intent, map_to_signal

    async with AsyncSessionLocal() as session:
        # Fetch the event we just created
        result = await session.execute(select(Event).where(Event.id == event_id))
        event_record = result.scalar_one_or_none()
        if not event_record:
            return

        try:
            event_record.status = "processing"
            await session.commit()

            signal: str
            if event_payload.raw_email_text:
                # Step 1 — PII anonymization runs locally; only the normalized
                # signal, never the raw text, is passed to the agentic Flow.
                clean_text, entities = anonymize(event_payload.raw_email_text)
                event_record.entities_masked = len(entities)
                event_record.ner_backend = ner_status()["backend"]

                # Step 2 — zero-shot NLI runs on the anonymized text.
                classification = classify_intent(clean_text)
                signal = map_to_signal(classification["dominant_signal"])
                event_record.nli_backend = classification["backend"]
            else:
                # Map event_type directly to internal signal taxonomy.
                signal_map = {
                    "feature_usage_dropped": "usage_drop",
                    "champion_inactive": "champion",
                    "competitor_mention": "competitor",
                    "payment_overdue": "payment",
                }
                signal = signal_map.get(event_payload.event_type, "usage_drop")

            account = await session.get(Account, event_payload.account_id)
            if account is not None:
                event_record.account_id = account.id
                risk_score = account.risk_score
            else:
                risk_score = 0.5

            event_record.signal = signal
            flow = RevenueRecoveryFlow()
            draft_result = await flow.kickoff_async(
                inputs={
                    "account_name": event_payload.account_name,
                    "signal": signal,
                    "risk_score": risk_score,
                    "days_since_login": event_payload.days_since_login or 0,
                }
            )
            if not isinstance(draft_result, dict):
                raise RuntimeError("CrewAI Flow did not return a draft.")

            session.add(
                Draft(
                    event_id=event_record.id,
                    account_name=event_payload.account_name,
                    signal=signal,
                    subject=draft_result["subject"],
                    body=draft_result["body"],
                    framework=draft_result["framework"],
                    model_used=draft_result["model_used"],
                    prompt_version=draft_result["prompt_version"],
                    status="pending",
                )
            )
            event_record.status = "completed"
            await session.commit()
        except Exception:
            event_record.status = "failed"
            await session.commit()
            logger.exception("event_processing_failed event_id=%s", event_id)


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
        "pipeline": "NER → NLI → CrewAI Flow → persisted draft → HITL",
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
    x_hubspot_signature_v3: str | None = Header(None, alias="X-HubSpot-Signature-v3"),
    x_hubspot_signature: str | None = Header(None, alias="X-HubSpot-Signature"),
    x_hubspot_signature_version: str | None = Header(None, alias="X-HubSpot-Signature-Version"),
    x_hubspot_request_timestamp: str | None = Header(None, alias="X-HubSpot-Request-Timestamp"),
    db: AsyncSession = Depends(get_db),
):
    """
    Inbound webhook receiver for HubSpot CRM events.
    Verifies HMAC SHA-256 signature when secret is configured, normalizes payload,
    persists the event, and triggers background processing.
    """
    import json

    from api.services.hubspot_service import parse_hubspot_payload, verify_hubspot_signature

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
