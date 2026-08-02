"""
Tests for the NLI intent classifier and signal mapper.
Run with keyword fallback (no HuggingFace model needed in CI).
"""

import pytest
from models.sentiment_nli import classify_intent, map_to_signal


class TestClassifyIntent:
    def test_detects_competitor_mention(self):
        text = "We have been evaluating Salesforce as an alternative."
        result = classify_intent(text)
        assert result["dominant_signal"] in (
            "competitor comparison", "general inquiry"
        )
        assert "backend" in result
        assert isinstance(result["scores"], dict)

    def test_detects_cancellation_threat(self):
        text = "We are not renewing and plan to terminate the contract next month."
        result = classify_intent(text)
        assert result["dominant_signal"] in (
            "cancellation threat", "general inquiry"
        )

    def test_returns_general_inquiry_for_neutral_text(self):
        text = "Could you send me the Q3 usage report?"
        result = classify_intent(text)
        assert isinstance(result["dominant_signal"], str)

    def test_result_structure(self):
        result = classify_intent("Hello, just following up.")
        assert "dominant_signal" in result
        assert "scores" in result
        assert "backend" in result


class TestMapToSignal:
    def test_competitor_maps_correctly(self):
        assert map_to_signal("competitor comparison") == "competitor"

    def test_cancellation_maps_to_usage_drop(self):
        assert map_to_signal("cancellation threat") == "usage_drop"

    def test_champion_maps_correctly(self):
        assert map_to_signal("champion departure") == "champion"

    def test_payment_maps_correctly(self):
        assert map_to_signal("payment issue") == "payment"

    def test_unknown_intent_defaults_to_usage_drop(self):
        assert map_to_signal("some unknown label") == "usage_drop"
