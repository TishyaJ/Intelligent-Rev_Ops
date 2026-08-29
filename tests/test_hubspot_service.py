"""
Tests for HubSpot Webhook Service & HMAC Signature Verification.
"""

import base64
import hashlib
import hmac
import time
import pytest

from api.services.hubspot_service import parse_hubspot_payload, verify_hubspot_signature


class TestHubSpotSignatureVerification:
    def test_empty_secret_allows_in_dev(self):
        """When client secret is empty, verification permits dev calls."""
        assert verify_hubspot_signature(b"{}", signature="", client_secret="") is True

    def test_valid_v1_signature(self):
        secret = "test_hubspot_secret"
        body = b'{"hello": "world"}'
        expected_sig = hashlib.sha256(secret.encode() + body).hexdigest()

        assert verify_hubspot_signature(
            request_body=body,
            signature=expected_sig,
            client_secret=secret,
            signature_version="v1",
        ) is True

    def test_valid_v2_signature(self):
        secret = "test_hubspot_secret"
        body = b'{"hello": "world"}'
        url = "https://api.revops.ai/webhooks/hubspot"
        expected_sig = hashlib.sha256(f"{secret}POST{url}{body.decode()}".encode()).hexdigest()

        assert verify_hubspot_signature(
            request_body=body,
            signature=expected_sig,
            client_secret=secret,
            url=url,
            signature_version="v2",
        ) is True

    def test_invalid_signature_rejected(self):
        secret = "test_hubspot_secret"
        body = b'{"hello": "world"}'
        fake_sig = "invalid_signature_hex_digest"

        assert verify_hubspot_signature(
            request_body=body,
            signature=fake_sig,
            client_secret=secret,
        ) is False

    def test_valid_v3_signature(self):
        secret = "test_hubspot_secret"
        body = b'{"dealId": 123}'
        timestamp = str(int(time.time() * 1000))
        url = "https://api.revops.ai/webhooks/hubspot"
        method = "POST"

        source_str = f"{method}{url}{body.decode('utf-8')}{timestamp}"
        sig_v3 = base64.b64encode(
            hmac.new(secret.encode(), source_str.encode(), hashlib.sha256).digest()
        ).decode()

        assert verify_hubspot_signature(
            request_body=body,
            signature=sig_v3,
            client_secret=secret,
            timestamp=timestamp,
            url=url,
            method=method,
            signature_version="v3",
        ) is True

    def test_stale_v3_signature_rejected(self):
        secret = "test_hubspot_secret"
        body = b'{"dealId": 123}'
        timestamp = "1672531199000"
        url = "https://api.revops.ai/webhooks/hubspot"
        source_str = f"POST{url}{body.decode()}{timestamp}"
        signature = base64.b64encode(
            hmac.new(secret.encode(), source_str.encode(), hashlib.sha256).digest()
        ).decode()

        assert verify_hubspot_signature(
            request_body=body,
            signature=signature,
            client_secret=secret,
            timestamp=timestamp,
            url=url,
            signature_version="v3",
            now=time.time(),
        ) is False


class TestHubSpotPayloadParsing:
    def test_parse_deal_closed_lost(self):
        payload = [
            {
                "subscriptionType": "deal.propertyChange",
                "propertyName": "dealstage",
                "propertyValue": "closedlost",
                "objectId": 501,
                "amount": 12000.0,
                "account_name": "Globex Corp",
            }
        ]
        parsed = parse_hubspot_payload(payload)
        assert parsed["event_type"] == "feature_usage_dropped"
        assert parsed["account_name"] == "Globex Corp"
        assert parsed["cmrr"] == 12000.0
        assert parsed["account_id"] == 501

    def test_parse_contact_departure(self):
        payload = {
            "subscriptionType": "contact.propertyChange",
            "propertyName": "jobtitle",
            "propertyValue": "Departed / Former VP",
            "objectId": 902,
            "account_name": "Initech Systems",
        }
        parsed = parse_hubspot_payload(payload)
        assert parsed["event_type"] == "champion_inactive"
        assert parsed["account_name"] == "Initech Systems"
