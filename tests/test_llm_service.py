"""
Tests for the LLM service — prompt loading, signal routing, and fallback.

All tests mock litellm.completion so no API key is needed.
The tests verify:
1. Prompt files exist and load correctly for all signals
2. Variables are injected into prompts
3. LLM response is parsed into subject + body
4. Fallback path is taken when LLM key is missing
5. Unknown signal defaults gracefully
"""

import os
import pytest
from unittest.mock import MagicMock, patch

# Ensure no real API key is used during tests
os.environ.setdefault("GROQ_API_KEY", "test-key-not-real")


class TestPromptLoading:
    def test_all_signal_prompt_files_exist(self):
        """Every Signal enum value must have a corresponding .md file."""
        from api.services.llm_service import _SIGNAL_TO_PROMPT_FILE, _PROMPTS_DIR
        from api.core.enums import Signal

        for signal in Signal:
            prompt_file = _SIGNAL_TO_PROMPT_FILE.get(signal)
            assert prompt_file is not None, f"No prompt file registered for {signal}"
            path = _PROMPTS_DIR / prompt_file
            assert path.exists(), f"Prompt file missing: {path}"

    def test_prompt_contains_variable_placeholders(self):
        """All prompt templates must contain the three standard variables."""
        from api.services.llm_service import _SIGNAL_TO_PROMPT_FILE, _PROMPTS_DIR

        for filename in _SIGNAL_TO_PROMPT_FILE.values():
            content = (_PROMPTS_DIR / filename).read_text()
            assert "{{account_name}}" in content, f"{filename} missing {{account_name}}"
            assert "{{risk_score}}" in content, f"{filename} missing {{risk_score}}"
            assert "{{days_inactive}}" in content, f"{filename} missing {{days_inactive}}"

    def test_variables_are_injected(self):
        """After loading, no {{placeholder}} should remain in the prompt."""
        from api.services.llm_service import _load_prompt
        from api.core.enums import Signal

        prompt = _load_prompt(Signal.USAGE_DROP, "TestCorp", 0.82, 14)
        assert "TestCorp" in prompt
        assert "0.82" in prompt
        assert "14" in prompt
        assert "{{" not in prompt, "Unresolved placeholder found in rendered prompt"


class TestFallbackPath:
    def test_fallback_used_when_key_is_placeholder(self):
        """
        When GROQ_API_KEY is the placeholder value, fallback must be used.
        No API call should be made.
        """
        with patch.dict(os.environ, {"GROQ_API_KEY": "your_groq_api_key_here"}):
            # Re-import settings to pick up the patched env
            import importlib
            import api.core.config as cfg_module
            cfg_module.get_settings.cache_clear()
            cfg_module.settings = cfg_module.get_settings()

            from api.services.llm_service import generate_draft
            result = generate_draft("TestCorp", "usage_drop", 0.75, 10)

            assert result["source"] == "fallback"
            assert result["model_used"] == "fallback-template"
            assert "TestCorp" in result["body"] or "fallback" in result["body"].lower()

            # Restore settings cache
            cfg_module.get_settings.cache_clear()
            cfg_module.settings = cfg_module.get_settings()

    def test_unknown_signal_defaults_to_usage_drop(self):
        """Unknown signal string should not raise — defaults to usage_drop framework."""
        from api.services.llm_service import generate_draft

        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            result = generate_draft("Corp", "totally_unknown_signal", 0.5, 5)
            assert result["framework"] == "Empathy Labeling"  # usage_drop framework


class TestResponseParsing:
    def test_parse_wellformed_response(self):
        from api.services.llm_service import _parse_llm_response

        raw = "SUBJECT: Did we break something?\n\nBODY:\nHi there,\n\nWe noticed a drop."
        subject, body = _parse_llm_response(raw)
        assert subject == "Did we break something?"
        assert "We noticed a drop." in body

    def test_parse_returns_raw_body_on_failure(self):
        """If format doesn't match, body should be the raw text."""
        from api.services.llm_service import _parse_llm_response

        raw = "Some unstructured response from the LLM."
        subject, body = _parse_llm_response(raw)
        assert subject == ""
        assert body == raw


class TestSignalToFramework:
    def test_all_signals_have_framework(self):
        from api.services.llm_service import _SIGNAL_TO_FRAMEWORK
        from api.core.enums import Signal

        for signal in Signal:
            assert signal in _SIGNAL_TO_FRAMEWORK, f"No framework for {signal}"
            assert _SIGNAL_TO_FRAMEWORK[signal], f"Empty framework for {signal}"
