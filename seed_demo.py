"""
Demo seed script — calls the running backend API to insert demo accounts.
Much faster than direct DB import because it avoids loading ML libraries.

Usage (backend must be running on port 8000):
    python seed_demo.py

Or seed to a different host:
    python seed_demo.py http://localhost:9000
"""

import json
import sys
import urllib.request
import urllib.error

BACKEND_URL = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"

DEMO_ACCOUNTS = [
    {
        "name": "Apex Dynamics",
        "tier": "Enterprise",
        "cmrr": 24000.0,
        "risk_score": 0.87,
        "signal": "usage_drop",
        "days_since_login": 22,
        "support_ticket_velocity": 4.2,
        "adoption_score": 31,
        "cmrr_trend": -8,
        "domain": "apexdynamics.io",
    },
    {
        "name": "Meridian Health",
        "tier": "Mid-Market",
        "cmrr": 8500.0,
        "risk_score": 0.76,
        "signal": "champion",
        "days_since_login": 14,
        "support_ticket_velocity": 2.8,
        "adoption_score": 44,
        "cmrr_trend": -3,
        "domain": "meridianhealth.com",
    },
    {
        "name": "Solaris Fintech",
        "tier": "Enterprise",
        "cmrr": 31000.0,
        "risk_score": 0.71,
        "signal": "competitor",
        "days_since_login": 9,
        "support_ticket_velocity": 1.5,
        "adoption_score": 52,
        "cmrr_trend": -12,
        "domain": "solarisfintech.com",
    },
    {
        "name": "Creston Logistics",
        "tier": "SMB",
        "cmrr": 2200.0,
        "risk_score": 0.68,
        "signal": "payment",
        "days_since_login": 31,
        "support_ticket_velocity": 0.9,
        "adoption_score": 38,
        "cmrr_trend": 0,
        "domain": "crestonlogistics.co",
    },
    {
        "name": "Vantage Media Group",
        "tier": "Mid-Market",
        "cmrr": 11500.0,
        "risk_score": 0.62,
        "signal": "usage_drop",
        "days_since_login": 17,
        "support_ticket_velocity": 3.1,
        "adoption_score": 49,
        "cmrr_trend": -5,
        "domain": "vantagemedia.group",
    },
    {
        "name": "NovaBridge SaaS",
        "tier": "Enterprise",
        "cmrr": 42000.0,
        "risk_score": 0.44,
        "signal": "usage_drop",
        "days_since_login": 5,
        "support_ticket_velocity": 0.4,
        "adoption_score": 78,
        "cmrr_trend": 4,
        "domain": "novabridge.io",
    },
    {
        "name": "Orbit Analytics",
        "tier": "SMB",
        "cmrr": 3800.0,
        "risk_score": 0.29,
        "signal": "usage_drop",
        "days_since_login": 2,
        "support_ticket_velocity": 0.2,
        "adoption_score": 91,
        "cmrr_trend": 7,
        "domain": "orbitanalytics.ai",
    },
]


def post_json(url: str, payload) -> dict:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def main():
    url = f"{BACKEND_URL}/api/accounts/import"
    print(f"Seeding {len(DEMO_ACCOUNTS)} accounts → {url}")
    try:
        result = post_json(url, DEMO_ACCOUNTS)
        print(f"✅ Seeded {result.get('imported', '?')} accounts successfully.")
    except urllib.error.URLError as e:
        print(f"❌ Could not reach backend at {BACKEND_URL}: {e}")
        print("   Make sure the backend is running:  uvicorn api.main:app --reload --port 8000")
        sys.exit(1)


if __name__ == "__main__":
    main()
