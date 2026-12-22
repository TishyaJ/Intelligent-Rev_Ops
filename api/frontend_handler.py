"""
Frontend API routes — serves the React dashboard.

GET  /api/accounts  — loads persisted accounts from PostgreSQL
POST /api/generate  — runs the LangGraph workflow and persists a pending draft

Design notes:
- Dashboard data comes from the Account table, never from frontend mock values.
- Draft generation delegates to the shared recovery service.
- Every generated draft is saved to the drafts table.
"""


from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.core.database import get_db
from api.core.enums import Signal
from api.core.models import Account, AgentRun, Draft, HitlDecision, KnowledgeDocument
from api.services.account_service import account_to_response, upsert_account
from api.services.email_service import EmailDeliveryError, send_approved_draft
from api.services.hubspot_client import HubSpotConfigurationError, sync_companies
from api.services.recovery_service import create_account_draft
from api.services.retrieval_service import contains_prompt_injection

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
    domain: str | None = None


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
    Run the policy-gated LangGraph recovery workflow and persist its pending draft.
    """
    account_result = await db.execute(select(Account).where(Account.id == req.account_id))
    account = account_result.scalar_one_or_none()
    if account is None:
        raise HTTPException(status_code=404, detail=f"Account #{req.account_id} not found.")

    draft_record, result, agent_run = await create_account_draft(db, account)
    await db.commit()

    return {
        "status": "success",
        "draft_id": draft_record.id,
        "agent_run_id": agent_run.id,
        "policy_decision": result["policy_decision"],
        "draft": {
            "subject": result["draft"]["subject"],
            "body": result["draft"]["body"],
            "framework": result["draft"]["framework"],
            "model_used": result["draft"]["model_used"],
            "source": result["draft"]["source"],
            "latency_ms": result["draft"]["latency_ms"],
            "retrieval_sources": result["retrieval_sources"],
        },
    }


def _run_to_response(run: AgentRun, include_trace: bool = False) -> dict:
    """Serialize a run without exposing draft or customer data in trace summaries."""
    data = {
        "id": run.id, "account_id": run.account_id, "event_id": run.event_id,
        "trigger": run.trigger, "autonomy_mode": run.autonomy_mode, "status": run.status,
        "error_message": run.error_message,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }
    if include_trace:
        data["steps"] = [{"node_name": s.node_name, "status": s.status, "summary": s.summary} for s in run.steps]
        data["proposals"] = [{"action_type": p.action_type, "risk_level": p.risk_level, "policy_decision": p.policy_decision, "approval_status": p.approval_status, "payload_summary": p.payload_summary} for p in run.proposals]
    return data


@router.get("/agent-runs")
async def list_agent_runs(limit: int = 20, db: AsyncSession = Depends(get_db)):
    """Return persisted workflow executions for the dashboard activity feed."""
    safe_limit = min(max(limit, 1), 100)
    result = await db.execute(select(AgentRun).order_by(AgentRun.started_at.desc()).limit(safe_limit))
    return {"runs": [_run_to_response(run) for run in result.scalars()]}


@router.get("/agent-runs/{run_id}")
async def get_agent_run(run_id: int, db: AsyncSession = Depends(get_db)):
    """Return a single dynamic run trace and its policy proposal."""
    result = await db.execute(
        select(AgentRun)
        .options(selectinload(AgentRun.steps), selectinload(AgentRun.proposals))
        .where(AgentRun.id == run_id)
    )
    run = result.scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail=f"Agent run #{run_id} not found.")
    return {"run": _run_to_response(run, include_trace=True)}


class KnowledgeDocumentRequest(BaseModel):
    """Operator-supplied, non-customer reference material for grounded drafting."""

    title: str = Field(min_length=3, max_length=300)
    content: str = Field(min_length=20, max_length=20_000)
    source_url: str | None = Field(default=None, max_length=1000)


@router.get("/knowledge/documents")
async def list_knowledge_documents(db: AsyncSession = Depends(get_db)):
    """List live RAG sources; raw content stays server-side until retrieval."""
    result = await db.execute(select(KnowledgeDocument).order_by(KnowledgeDocument.updated_at.desc()))
    return {"documents": [
        {
            "id": document.id,
            "title": document.title,
            "source_url": document.source_url,
            "status": document.status,
            "created_at": document.created_at.isoformat() if document.created_at else None,
        }
        for document in result.scalars()
    ]}


@router.post("/knowledge/documents", status_code=201)
async def create_knowledge_document(
    payload: KnowledgeDocumentRequest, db: AsyncSession = Depends(get_db)
):
    """Add a curated RAG source after rejecting obvious instruction-override text."""
    if contains_prompt_injection(payload.content):
        raise HTTPException(
            status_code=422,
            detail="Document contains instruction-like text and cannot be used as trusted context.",
        )
    document = KnowledgeDocument(**payload.model_dump())
    db.add(document)
    await db.flush()
    return {"id": document.id, "title": document.title, "status": document.status}


# ── HITL (Human-in-the-Loop) Decision endpoints ───────────────────────────────

class HitlActionRequest(BaseModel):
    feedback: str | None = None
    reviewer: str | None = "Account Executive"


class HitlReviseRequest(BaseModel):
    subject: str | None = None
    body: str
    feedback: str | None = None
    reviewer: str | None = "Account Executive"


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


def _add_decision(
    db: AsyncSession,
    draft_id: int,
    decision: str,
    feedback: str | None,
    reviewer: str | None,
) -> None:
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
