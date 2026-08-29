"""
HubSpot Webhook Service — Signature Verification & CRM Payload Normalization

Supports:
- HMAC SHA-256 webhook signature verification (HubSpot v2 / v3)
- HubSpot deal / contact change event parsing into internal WebhookEvent
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import time
from typing import Any, Optional

logger = logging.getLogger(__name__)

_V3_MAX_AGE_SECONDS = 300
_URI_DECODE_MAP = {
    "%3A": ":", "%2F": "/", "%3F": "?", "%40": "@", "%21": "!",
    "%24": "$", "%27": "'", "%28": "(", "%29": ")", "%2A": "*",
    "%2C": ",", "%3B": ";",
}


def _decode_hubspot_uri(uri: str) -> str:
    """Decode the URL-encoded characters HubSpot specifies for v3 signing."""
    for encoded, decoded in _URI_DECODE_MAP.items():
        uri = uri.replace(encoded, decoded).replace(encoded.lower(), decoded)
    return uri


def verify_hubspot_signature(
    request_body: bytes,
    signature: str,
    client_secret: str,
    timestamp: str = "",
    url: str = "",
    method: str = "POST",
    signature_version: str = "v1",
    now: Optional[float] = None,
) -> bool:
    """
    Verify incoming HubSpot webhook signature using HMAC-SHA256.

    Supports HubSpot's documented signature formats:
    - v1: SHA256(client_secret + body)
    - v2: SHA256(client_secret + method + URI + body)
    - v3: Base64(HMAC-SHA256(method + URI + body + timestamp, client_secret))

    A v3 request older than five minutes is rejected to prevent replay attacks.
    """
    if not client_secret or not signature:
        # In development without HUBSPOT_CLIENT_SECRET, log a warning and return True if secret is empty
        if not client_secret:
            logger.debug("HubSpot verification bypassed: HUBSPOT_CLIENT_SECRET not configured.")
            return True
        return False

    version = signature_version.lower()
    body = request_body.decode("utf-8", errors="strict")

    if version == "v3":
        try:
            timestamp_ms = int(timestamp)
        except (TypeError, ValueError):
            return False
        request_age = abs((now if now is not None else time.time()) - timestamp_ms / 1000)
        if request_age > _V3_MAX_AGE_SECONDS:
            logger.warning("Rejected stale HubSpot v3 webhook request.")
            return False

        source_string = f"{method.upper()}{_decode_hubspot_uri(url)}{body}{timestamp}"
        expected_v3 = base64.b64encode(
            hmac.new(client_secret.encode("utf-8"), source_string.encode("utf-8"), hashlib.sha256).digest()
        ).decode("utf-8")
        return hmac.compare_digest(signature, expected_v3)

    if version == "v2":
        source_string = f"{client_secret}{method.upper()}{url}{body}"
    elif version == "v1":
        source_string = f"{client_secret}{body}"
    else:
        logger.warning("Rejected HubSpot webhook with unsupported signature version: %s", version)
        return False

    expected = hashlib.sha256(source_string.encode("utf-8")).hexdigest()
    return hmac.compare_digest(signature.lower(), expected.lower())


def parse_hubspot_payload(raw_payload: Any) -> dict:
    """
    Normalizes a HubSpot webhook event payload into internal RevOps event parameters.

    HubSpot delivers events as a list of subscription objects:
    [
      {
        "subscriptionType": "deal.propertyChange",
        "propertyName": "dealstage",
        "propertyValue": "closedlost",
        "objectId": 12345,
        ...
      }
    ]
    """
    # If list, take the first event
    item = raw_payload[0] if isinstance(raw_payload, list) and raw_payload else raw_payload
    if not isinstance(item, dict):
        return {
            "event_type": "generic_hubspot_signal",
            "account_id": 0,
            "account_name": "HubSpot Account",
            "cmrr": 0.0,
        }

    sub_type = item.get("subscriptionType", "contact.propertyChange")
    prop_name = item.get("propertyName", "")
    prop_val = str(item.get("propertyValue", ""))
    object_id = int(item.get("objectId", 0) or 0)

    account_name = item.get("account_name") or f"HubSpot Entity #{object_id or '001'}"
    cmrr = float(item.get("cmrr", item.get("amount", 3500.0)) or 3500.0)
    raw_email_text = item.get("email_body") or item.get("message")

    # Map HubSpot subscription triggers to internal event types
    if "dealstage" in prop_name or "stage" in prop_name:
        if any(w in prop_val.lower() for w in ("lost", "churn", "cancel", "downgrade")):
            event_type = "feature_usage_dropped"
        else:
            event_type = "deal_stage_changed"
    elif "contact" in sub_type or "jobtitle" in prop_name or "depart" in prop_val.lower():
        event_type = "champion_inactive"
    elif "competitor" in prop_name or "competitor" in prop_val.lower():
        event_type = "competitor_mention"
    else:
        event_type = "feature_usage_dropped"

    return {
        "event_type": event_type,
        "account_id": object_id or 1,
        "account_name": account_name,
        "cmrr": cmrr,
        "days_since_login": int(item.get("days_since_last_login", 12)),
        "raw_email_text": raw_email_text,
    }
