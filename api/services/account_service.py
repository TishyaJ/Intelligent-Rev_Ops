"""Account import and presentation helpers.

This module is deliberately provider-neutral: manual demo data and HubSpot data
both become Account records, so the dashboard never reads mock CSVs directly.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.enums import Signal
from api.core.models import Account


def account_to_response(account: Account) -> dict[str, Any]:
    """Convert the persistence model to the stable dashboard API shape."""
    return {
        "id": account.id,
        "name": account.name,
        "tier": account.tier,
        "cmrr": round(account.cmrr, 2),
        "risk": round(account.risk_score, 4),
        "signal": account.signal,
        "tone": account.tone or "neutral",
        "days": account.days_since_login,
        "tickets": round(account.support_ticket_velocity, 1),
        "adopt": account.adoption_score,
        "cmrr_trend": account.cmrr_trend,
        "competitor": account.has_competitor_signal,
        "champion": account.has_champion_signal,
        "source": account.source,
    }


async def upsert_account(
    db: AsyncSession,
    *,
    name: str,
    tier: str = "Mid-Market",
    cmrr: float = 0.0,
    risk_score: float = 0.5,
    signal: str = Signal.USAGE_DROP.value,
    days_since_login: int = 0,
    support_ticket_velocity: float = 0.0,
    adoption_score: int = 50,
    cmrr_trend: int = 0,
    domain: str | None = None,
    hubspot_company_id: str | None = None,
    source: str = "manual",
) -> Account:
    """Create or update one account. Deduplication priority:
    1. HubSpot company ID (when syncing from CRM)
    2. Domain (when domain is provided)
    3. Name (last-resort fallback)
    This prevents duplicates when seed_demo.py is run multiple times.
    """
    account: Account | None = None

    if hubspot_company_id:
        result = await db.execute(
            select(Account).where(Account.hubspot_company_id == str(hubspot_company_id))
        )
        account = result.scalar_one_or_none()

    if account is None and domain:
        result = await db.execute(
            select(Account).where(Account.domain == domain)
        )
        account = result.scalar_one_or_none()

    if account is None:
        result = await db.execute(
            select(Account).where(Account.name == name)
        )
        account = result.scalar_one_or_none()

    if account is None:
        account = Account(name=name)
        db.add(account)

    account.name = name
    account.tier = tier
    account.cmrr = max(float(cmrr), 0.0)
    account.risk_score = min(max(float(risk_score), 0.0), 1.0)
    account.signal = signal if signal in {item.value for item in Signal} else Signal.USAGE_DROP.value
    account.days_since_login = max(int(days_since_login), 0)
    account.support_ticket_velocity = max(float(support_ticket_velocity), 0.0)
    account.adoption_score = min(max(int(adoption_score), 0), 100)
    account.cmrr_trend = int(cmrr_trend)
    account.domain = domain
    account.hubspot_company_id = str(hubspot_company_id) if hubspot_company_id else None
    account.source = source
    account.has_competitor_signal = account.signal == Signal.COMPETITOR.value
    account.has_champion_signal = account.signal == Signal.CHAMPION.value
    account.tone = "passive-aggressive" if account.risk_score >= 0.75 else "neutral"
    return account

