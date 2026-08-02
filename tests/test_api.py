"""
Tests for the FastAPI application — health endpoint and basic routing.
Uses TestClient (sync) so no async fixtures needed yet.
"""

import pytest
from fastapi.testclient import TestClient

from api.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_body(self, client):
        data = response = client.get("/health").json()
        assert data["status"] == "operational"
        assert "version" in data

    def test_root_redirects(self, client):
        # Root should redirect to /docs
        response = client.get("/", follow_redirects=False)
        assert response.status_code in (301, 302, 307, 308)


class TestAccountsEndpoint:
    def test_accounts_returns_list(self, client):
        response = client.get("/api/accounts")
        assert response.status_code == 200
        data = response.json()
        assert "accounts" in data
        assert isinstance(data["accounts"], list)

    def test_accounts_have_required_fields(self, client):
        response = client.get("/api/accounts")
        accounts = response.json()["accounts"]
        if accounts:
            account = accounts[0]
            required_fields = {"id", "name", "risk", "signal", "cmrr"}
            assert required_fields.issubset(account.keys()), (
                f"Missing fields: {required_fields - account.keys()}"
            )

    def test_accounts_sorted_by_risk_descending(self, client):
        response = client.get("/api/accounts")
        accounts = response.json()["accounts"]
        if len(accounts) > 1:
            risks = [a["risk"] for a in accounts]
            assert risks == sorted(risks, reverse=True), (
                "Accounts should be sorted highest risk first"
            )
