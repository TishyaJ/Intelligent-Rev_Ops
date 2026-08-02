"""
Tests for the NER (PII anonymization) module.
These run without any LLM API keys or database — pure local logic.
"""

import pytest
from models.ner_extractor import anonymize, get_status


class TestAnonymize:
    def test_masks_email(self):
        text = "Contact me at john@acme.com for details."
        result, entities = anonymize(text)
        assert "[EMAIL]" in result
        assert "john@acme.com" not in result

    def test_masks_phone_number(self):
        text = "Call me at 555-867-5309 anytime."
        result, entities = anonymize(text)
        assert "[PHONE]" in result
        assert "555-867-5309" not in result

    def test_preserves_non_pii_text(self):
        text = "Our usage dropped by 45% last week."
        result, _ = anonymize(text)
        # Core business content must survive anonymization
        assert "usage" in result
        assert "45%" in result

    def test_returns_entity_list(self):
        text = "John Smith called about the invoice."
        _, entities = anonymize(text)
        # Should return a list (even if empty when spaCy not installed)
        assert isinstance(entities, list)

    def test_handles_empty_string(self):
        result, entities = anonymize("")
        assert result == ""
        assert entities == []

    def test_handles_no_pii(self):
        text = "Feature usage declined significantly."
        result, entities = anonymize(text)
        assert result == text    # No masking needed
        assert entities == []


class TestGetStatus:
    def test_returns_dict_with_backend(self):
        status = get_status()
        assert isinstance(status, dict)
        assert "backend" in status
        assert "local_only" in status
        assert status["local_only"] is True
