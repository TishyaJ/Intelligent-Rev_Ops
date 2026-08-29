"""
Frontend API routes — serves the React dashboard.

GET  /api/accounts  — loads persisted accounts from PostgreSQL
POST /api/generate  — generates a draft via llm_service, persists to DB

Design notes:
- Dashboard data comes from the Account table, never from frontend mock values.
- Draft generation delegates entirely to api/services/llm_service.generate_draft().
- Every generated draft is saved to the drafts table.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from api.core.database import get_db
from api.core.enums import Signal
from api.core.models import Account, Draft, Event, HitlDecision
from api.services.account_service import account_to_response, upsert_account
from api.services.email_service import EmailDeliveryError, send_approved_draft
from api.services.hubspot_client import HubSpotConfigurationError, sync_companies

router = APIRouter()

_REVIEWABLE_STATUSES = {"pending", "revised"}


@router.get("/accounts")
async def get_accounts(db: AsyncSession = Depends(get_db)):
    """Return persisted accounts, ordered by highest risk first."""
    result = await db.execute(select(Account).order_by(Account.risk_score.desc()).limit(100))
    return {"status": "success", "accounts": [account_to_response(a) for a in result.scalars()]}


class AccountImport(BaseModel):
    """Small, explicit schema for manually feeding non-sensitive demo account data."""

    name: str = Field(min_length=1, max_length=200)
    tier: str = "Mid-Market"
    cmrr: float = Field(default=0.0, ge=0)
    risk_score: float = Field(default=0.5, ge=0, le=1)
    signal: Signal = Signal.USAGE_DROP
    days_since_login: int = Field(default=0, ge=0)
    support_ticket_velocity: float = Field(default=0.0, ge=0)
    adoption_score: int = Field(default=50, ge=0, le=100)
    cmrr_trend: int = 0
    domain: Optional[str] = None


@router.post("/accounts/import")
async def import_accounts(
    payload: list[AccountImport], db: AsyncSession = Depends(get_db)
):
    """Import manual/demo accounts into PostgreSQL. Add auth before public deployment."""
    if not payload:
        raise HTTPException(status_code=422, detail="Provide at least one account.")
    accounts = []
    for item in payload:
        account = await upsert_account(db, **item.model_dump(), source="manual")
        accounts.append(account)
    await db.commit()
    return {"status": "success", "imported": len(accounts), "accounts": [account_to_response(a) for a in accounts]}


@router.post("/accounts/sync/hubspot")
async def sync_hubspot_accounts(db: AsyncSession = Depends(get_db)):
    """Pull HubSpot companies into PostgreSQL using the configured private-app token."""
    try:
        count = await sync_companies(db)
    except HubSpotConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "success", "source": "hubspot", "synced": count}


# ── Draft generation endpoint ─────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    account_id: int


@router.post("/generate")
async def generate_draft(req: GenerateRequest, db: AsyncSession = Depends(get_db)):
    """
    Generate a recovery email draft and persist it to the database.

    The draft is always saved regardless of whether an LLM was used.
    Status is set to 'pending' — awaiting HITL approval.
    """
    from api.services.llm_service import generate_draft as llm_generate

    account_result = await db.execute(select(Account).where(Account.id == req.account_id))
    account = account_result.scalar_one_or_none()
    if account is None:
        raise HTTPException(status_code=404, detail=f"Account #{req.account_id} not found.")

    result = llm_generate(
        account_name=account.name,
        signal=account.signal,
        risk_score=account.risk_score,
        days_inactive=account.days_since_login,
    )

    # Persist to DB — always, whether LLM or fallback
    # We create a stub Event for directly-generated drafts (no webhook trigger)
    stub_event = Event(
        account_id=account.id,
        event_type="direct_generate",
        signal=account.signal,
        status="completed",
    )
    db.add(stub_event)
    await db.flush()

    draft_record = Draft(
        event_id=stub_event.id,
        account_name=account.name,
        signal=account.signal,
        subject=result["subject"],
        body=result["body"],
        framework=result["framework"],
        model_used=result["model_used"],
        prompt_version=result["prompt_version"],
        status="pending",
    )
    db.add(draft_record)
    await db.flush()
    draft_id = draft_record.id
    await db.commit()

    return {
        "status": "success",
        "draft_id": draft_id,
        "draft": {
            "subject": result["subject"],
            "body": result["body"],
            "framework": result["framework"],
            "model_used": result["model_used"],
            "source": result["source"],
            "latency_ms": result["latency_ms"],
        },
    }


# ── HITL (Human-in-the-Loop) Decision endpoints ───────────────────────────────

class HitlActionRequest(BaseModel):
    feedback: Optional[str] = None
    reviewer: Optional[str] = "Account Executive"


class HitlReviseRequest(BaseModel):
    subject: Optional[str] = None
    body: str
    feedback: Optional[str] = None
    reviewer: Optional[str] = "Account Executive"


class DeliverDraftRequest(BaseModel):
    """Recipient is used only for this request and is intentionally not persisted."""

    recipient_email: str = Field(min_length=3, max_length=320)


def _assert_reviewable(draft: Draft) -> None:
    """Prevent a terminal human decision from being silently overwritten."""
    if draft.status not in _REVIEWABLE_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"Draft #{draft.id} is already {draft.status} and cannot be reviewed again.",
        )


def _add_decision(db: AsyncSession, draft_id: int, decision: str, feedback: Optional[str], reviewer: Optional[str]) -> None:
    """Append a review event; never overwrite prior human feedback."""
    db.add(HitlDecision(
        draft_id=draft_id,
        decision=decision,
        feedback=feedback,
        reviewer=reviewer,
    ))


@router.post("/drafts/{draft_id}/approve")
async def approve_draft(
    draft_id: int,
    req: HitlActionRequest = HitlActionRequest(),
    db: AsyncSession = Depends(get_db),
):
    """
    Approve an AI-generated recovery draft for dispatch.
    Persists decision to hitl_decisions table and marks draft status 'approved'.
    """
    result = await db.execute(select(Draft).where(Draft.id == draft_id))
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft #{draft_id} not found.")
    _assert_reviewable(draft)

    draft.status = "approved"
    _add_decision(db, draft_id, "approved", req.feedback, req.reviewer)

    await db.commit()
    return {
        "status": "success",
        "draft_id": draft_id,
        "action": "approved",
        "message": f"Draft #{draft_id} approved for {draft.account_name}.",
    }


@router.post("/drafts/{draft_id}/reject")
async def reject_draft(
    draft_id: int,
    req: HitlActionRequest = HitlActionRequest(),
    db: AsyncSession = Depends(get_db),
):
    """
    Reject an AI-generated recovery draft.
    Captures human feedback for model continuous improvement.
    """
    result = await db.execute(select(Draft).where(Draft.id == draft_id))
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft #{draft_id} not found.")
    _assert_reviewable(draft)

    draft.status = "rejected"
    _add_decision(db, draft_id, "rejected", req.feedback, req.reviewer)

    await db.commit()
    return {
        "status": "success",
        "draft_id": draft_id,
        "action": "rejected",
        "message": f"Draft #{draft_id} rejected.",
    }


@router.post("/drafts/{draft_id}/deliver")
async def deliver_draft(
    draft_id: int,
    req: DeliverDraftRequest,
    db: AsyncSession = Depends(get_db),
):
    """Explicitly send an already-approved draft; disabled by default in settings."""
    result = await db.execute(select(Draft).where(Draft.id == draft_id))
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft #{draft_id} not found.")
    try:
        message = await send_approved_draft(db, draft, req.recipient_email)
    except EmailDeliveryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "status": "success",
        "draft_id": draft.id,
        "delivery_status": message.status,
        "provider": message.provider,
        "provider_message_id": message.provider_message_id,
    }


@router.post("/drafts/{draft_id}/revise")
async def revise_draft(
    draft_id: int,
    req: HitlReviseRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Revise and update an AI-generated draft before approval.
    """
    result = await db.execute(select(Draft).where(Draft.id == draft_id))
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(status_code=404, detail=f"Draft #{draft_id} not found.")
    _assert_reviewable(draft)

    if req.subject:
        draft.subject = req.subject
    draft.body = req.body
    draft.status = "revised"

    _add_decision(db, draft_id, "revised", req.feedback, req.reviewer)

    await db.commit()
    return {
        "status": "success",
        "draft_id": draft_id,
        "action": "revised",
        "draft": {
            "subject": draft.subject,
            "body": draft.body,
            "status": draft.status,
        },
    }


@router.get("/drafts")
async def list_drafts(limit: int = 50, db: AsyncSession = Depends(get_db)):
    """List recent generated drafts and their HITL status."""
    result = await db.execute(
        select(Draft).order_by(Draft.generated_at.desc()).limit(limit)
    )
    drafts = result.scalars().all()
    return {
        "drafts": [
            {
                "id": d.id,
                "account_name": d.account_name,
                "signal": d.signal,
                "subject": d.subject,
                "framework": d.framework,
                "status": d.status,
                "model_used": d.model_used,
                "generated_at": d.generated_at.isoformat() if d.generated_at else None,
            }
            for d in drafts
        ]
    }
