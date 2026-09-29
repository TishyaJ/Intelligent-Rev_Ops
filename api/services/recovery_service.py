"""Shared orchestration and persistence for recovery-email drafts."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from agents.orchestrator import RevenueRecoveryFlow
from api.core.models import Account, Draft, Event


async def run_recovery_flow(
    *, account_name: str, signal: str, risk_score: float, days_since_login: int
) -> dict[str, Any]:
    """Run the deterministic CrewAI Flow and validate its draft-shaped output."""
    result = await RevenueRecoveryFlow().kickoff_async(
        inputs={
            "account_name": account_name,
            "signal": signal,
            "risk_score": risk_score,
            "days_since_login": days_since_login,
        }
    )
    if not isinstance(result, dict):
        raise RuntimeError("CrewAI Flow did not return a draft.")
    return result


def build_pending_draft(
    *, event_id: int, account_name: str, signal: str, result: dict[str, Any]
) -> Draft:
    """Build one auditable pending draft from a Flow result."""
    return Draft(
        event_id=event_id,
        account_name=account_name,
        signal=signal,
        subject=str(result["subject"]),
        body=str(result["body"]),
        framework=str(result["framework"]),
        model_used=str(result["model_used"]),
        prompt_version=str(result["prompt_version"]),
        status="pending",
    )


async def create_account_draft(db: AsyncSession, account: Account) -> tuple[Draft, dict[str, Any]]:
    """Create an event and a pending CrewAI-generated draft for one account."""
    event = Event(
        account_id=account.id,
        event_type="direct_generate",
        signal=account.signal,
        status="processing",
    )
    db.add(event)
    await db.flush()

    result = await run_recovery_flow(
        account_name=account.name,
        signal=account.signal,
        risk_score=account.risk_score,
        days_since_login=account.days_since_login,
    )
    draft = build_pending_draft(
        event_id=event.id,
        account_name=account.name,
        signal=account.signal,
        result=result,
    )
    db.add(draft)
    event.status = "completed"
    await db.flush()
    return draft, result
