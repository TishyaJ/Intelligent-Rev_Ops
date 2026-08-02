"""
Tests for FastAPI endpoints — uses SQLite (no Postgres needed).
All tests use the `test_client` fixture from conftest.py.
"""

import pytest
from sqlalchemy import select

from api.core.models import Event


class TestHealthEndpoint:
    def test_health_returns_200(self, test_client):
        response = test_client.get("/health")
        assert response.status_code == 200

    def test_health_body(self, test_client):
        data = test_client.get("/health").json()
        assert data["status"] == "operational"
        assert "version" in data

    def test_root_redirects_to_docs(self, test_client):
        response = test_client.get("/", follow_redirects=False)
        assert response.status_code in (301, 302, 307, 308)


class TestAccountsEndpoint:
    def test_accounts_returns_200(self, test_client):
        response = test_client.get("/api/accounts")
        assert response.status_code == 200

    def test_accounts_have_required_fields(self, test_client):
        response = test_client.get("/api/accounts")
        accounts = response.json().get("accounts", [])
        if accounts:
            required = {"id", "name", "risk", "signal", "cmrr"}
            missing = required - accounts[0].keys()
            assert not missing, f"Missing fields in account: {missing}"

    def test_accounts_sorted_by_risk_descending(self, test_client):
        response = test_client.get("/api/accounts")
        accounts = response.json().get("accounts", [])
        if len(accounts) > 1:
            risks = [a["risk"] for a in accounts]
            assert risks == sorted(risks, reverse=True), (
                "Accounts must be sorted highest-risk first"
            )


class TestWebhookEndpoint:
    def test_webhook_event_accepted(self, test_client):
        """Webhook should return 200 and event_id immediately."""
        payload = {
            "event_type": "feature_usage_dropped",
            "account_id": 1,
            "account_name": "TestCorp",
            "cmrr": 3000.0,
            "days_since_login": 20,
        }
        response = test_client.post("/webhooks/event", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert "event_id" in data
        assert isinstance(data["event_id"], int)

    def test_webhook_event_persisted(self, test_client, db_session):
        """After webhook call, event record must exist in the database."""
        import asyncio

        payload = {
            "event_type": "champion_inactive",
            "account_id": 2,
            "account_name": "PersistCorp",
            "cmrr": 5000.0,
        }
        response = test_client.post("/webhooks/event", json=payload)
        assert response.status_code == 200
        event_id = response.json()["event_id"]

        # Query the DB directly to verify the event was saved
        async def check():
            result = await db_session.execute(
                select(Event).where(Event.id == event_id)
            )
            return result.scalar_one_or_none()

        event = asyncio.get_event_loop().run_until_complete(check())
        assert event is not None, "Event was not found in the database"
        assert event.event_type == "champion_inactive"

    def test_get_events_returns_list(self, test_client):
        """GET /webhooks/events should return a list of events."""
        response = test_client.get("/webhooks/events")
        assert response.status_code == 200
        data = response.json()
        assert "events" in data
        assert isinstance(data["events"], list)
