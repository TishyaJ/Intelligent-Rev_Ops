"""Minimal HubSpot Companies API client and database synchronizer.

It uses a private-app token for a single-account demo. OAuth belongs in a later
multi-tenant version, not in this first integration.
"""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.services.account_service import upsert_account


class HubSpotConfigurationError(RuntimeError):
    """Raised when a sync is requested without a configured HubSpot token."""


async def fetch_companies(limit: int | None = None) -> list[dict[str, Any]]:
    """Read one page of companies from HubSpot with only needed properties."""
    if not settings.hubspot_access_token:
        raise HubSpotConfigurationError("HUBSPOT_ACCESS_TOKEN is not configured.")

    params = {
        "limit": min(limit or settings.hubspot_sync_limit, 100),
        "properties": "name,domain,annualrevenue,industry",
    }
    headers = {"Authorization": f"Bearer {settings.hubspot_access_token}"}
    url = f"{settings.hubspot_api_base_url.rstrip('/')}/crm/v3/objects/companies"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, params=params, headers=headers)
        response.raise_for_status()
    return response.json().get("results", [])


async def sync_companies(db: AsyncSession, limit: int | None = None) -> int:
    """Upsert HubSpot companies into local accounts and return the processed count."""
    companies = await fetch_companies(limit)
    for company in companies:
        properties = company.get("properties") or {}
        annual_revenue = properties.get("annualrevenue")
        try:
            revenue = float(annual_revenue) if annual_revenue else 0.0
        except (TypeError, ValueError):
            revenue = 0.0

        await upsert_account(
            db,
            name=properties.get("name") or f"HubSpot company {company['id']}",
            domain=properties.get("domain") or None,
            # Annual revenue is not CMRR; retain it as 0 until product telemetry
            # or a dedicated contract-value mapping is available.
            cmrr=0.0,
            tier="Enterprise" if revenue >= 1_000_000 else "Mid-Market",
            hubspot_company_id=str(company["id"]),
            source="hubspot",
        )
    await db.commit()
    return len(companies)
