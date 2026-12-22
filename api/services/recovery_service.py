"""Run and persist the policy-gated LangGraph recovery workflow."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from api.agents.recovery_graph import run_recovery_graph
from api.core.config import settings
from api.core.models import Account, ActionProposal, AgentRun, AgentStep, Draft, Event
from api.services.retrieval_service import build_grounded_context, retrieve_trusted_sources


def build_pending_draft(
    *, event_id: int, account_name: str, signal: str, result: dict[str, Any]
) -> Draft:
    """Build one auditable pending draft from a graph result."""
    draft = result["draft"]
    return Draft(
        event_id=event_id,
        account_name=account_name,
        signal=signal,
        subject=str(draft["subject"]),
        body=str(draft["body"]),
        framework=str(draft["framework"]),
        model_used=str(draft["model_used"]),
        prompt_version=str(draft["prompt_version"]),
        status="pending",
    )


async def run_recovery_workflow(
    db: AsyncSession,
    *,
    event: Event,
    account_name: str,
    signal: str,
    risk_score: float,
    days_since_login: int,
    trigger: str,
    account_id: int | None = None,
) -> tuple[Draft, dict[str, Any], AgentRun]:
    """Execute LangGraph, save its trace, and create a human-reviewable draft."""
    run = AgentRun(
        account_id=account_id or event.account_id,
        event_id=event.id,
        trigger=trigger,
        autonomy_mode=settings.autonomy_mode,
        status="running",
    )
    db.add(run)
    await db.flush()
    try:
        sources = await retrieve_trusted_sources(
            db, query=f"{signal} {account_name} recovery", limit=3
        )
        result = await run_recovery_graph(
            account_name=account_name,
            signal=signal,
            risk_score=risk_score,
            days_since_login=days_since_login,
            autonomy_mode=settings.autonomy_mode,
            grounded_context=build_grounded_context(sources),
            retrieval_sources=[source.to_response() for source in sources],
        )
        for step in result["steps"]:
            db.add(AgentStep(run_id=run.id, **step))
        db.add(ActionProposal(run_id=run.id, approval_status="pending", **result["action_proposal"]))
        if result["policy_decision"] != "requires_human_approval":
            run.status = "blocked"
            run.completed_at = datetime.now(UTC).replace(tzinfo=None)
            raise RuntimeError(f"Recovery draft blocked: {result['critic_summary']}")
        draft = build_pending_draft(
            event_id=event.id, account_name=account_name, signal=signal, result=result
        )
        db.add(draft)
        event.status = "completed"
        run.status = "completed"
        run.completed_at = datetime.now(UTC).replace(tzinfo=None)
        await db.flush()
        return draft, result, run
    except Exception as exc:
        event.status = "failed"
        run.status = "failed" if run.status == "running" else run.status
        run.error_message = str(exc)[:2000]
        run.completed_at = datetime.now(UTC).replace(tzinfo=None)
        await db.flush()
        raise


async def create_account_draft(
    db: AsyncSession, account: Account
) -> tuple[Draft, dict[str, Any], AgentRun]:
    """Create an event and a pending LangGraph-generated draft for one account."""
    event = Event(
        account_id=account.id,
        event_type="direct_generate",
        signal=account.signal,
        status="processing",
    )
    db.add(event)
    await db.flush()

    return await run_recovery_workflow(
        db,
        event=event,
        account_name=account.name,
        signal=account.signal,
        risk_score=account.risk_score,
        days_since_login=account.days_since_login,
        trigger="dashboard",
        account_id=account.id,
    )
