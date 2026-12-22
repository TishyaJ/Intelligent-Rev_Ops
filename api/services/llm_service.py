"""
LLM Service — the single place in the codebase that calls an LLM.

Design principles:
- One function: generate_draft(). Call it from anywhere without knowing which
  LLM or model is being used.
- Prompts are loaded from .md files in agents/prompts/, not written in Python.
- Model name comes from settings, not hardcoded.
- If the LLM call fails for any reason, fall back to a structurally equivalent
  template-rendered response so the API never returns an empty draft.
- Every call is logged with: model used, latency, estimated token count.

Groq is the hosted default. An Ollama model can be selected for local-only
generation without an API key.
"""

import logging
import re
import time
from pathlib import Path

from api.core.config import settings
from api.core.enums import Signal

logger = logging.getLogger(__name__)

# ── Prompt file registry ──────────────────────────────────────────────────────
# Maps each Signal to its .md file in agents/prompts/.
# To add a new signal type: add the Signal enum value, create the .md file.

_PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "agents" / "prompts"

_SIGNAL_TO_PROMPT_FILE: dict[Signal, str] = {
    Signal.USAGE_DROP: "usage_drop.md",
    Signal.CHAMPION:   "champion_leaves.md",
    Signal.COMPETITOR: "competitor.md",
    Signal.PAYMENT:    "payment.md",
}

_SIGNAL_TO_FRAMEWORK: dict[Signal, str] = {
    Signal.USAGE_DROP: "Empathy Labeling",
    Signal.CHAMPION:   "Continuity Bridge",
    Signal.COMPETITOR: "Tactical Mirroring",
    Signal.PAYMENT:    "Proactive Transparency",
}


# ── Prompt loading ────────────────────────────────────────────────────────────

def _load_prompt(signal: Signal, account_name: str, risk_score: float, days_inactive: int) -> str:
    """
    Load the prompt template for a signal and inject runtime variables.

    Variables use {{name}} syntax in the .md files — simple string replacement,
    no Jinja2 dependency needed for this level of complexity.
    """
    prompt_file = _SIGNAL_TO_PROMPT_FILE.get(signal)
    if not prompt_file:
        raise ValueError(f"No prompt template registered for signal: {signal!r}")

    template_path = _PROMPTS_DIR / prompt_file
    if not template_path.exists():
        raise FileNotFoundError(
            f"Prompt file not found: {template_path}. "
            "Create agents/prompts/{prompt_file} to fix this."
        )

    template = template_path.read_text(encoding="utf-8")

    # Inject runtime values — simple replace, keep it readable
    prompt = (
        template
        .replace("{{account_name}}", account_name)
        .replace("{{risk_score}}", f"{risk_score:.2f}")
        .replace("{{days_inactive}}", str(days_inactive))
    )
    return prompt


# ── Response parsing ──────────────────────────────────────────────────────────

def _parse_llm_response(raw: str) -> tuple[str, str]:
    """
    Parse the LLM output into (subject, body).

    Expected format (enforced by all prompt templates):
        SUBJECT: <line>

        BODY:
        <paragraphs>

    Returns ("", raw) if parsing fails — caller logs the malformed response.
    """
    subject_match = re.search(r"SUBJECT:\s*(.+)", raw, re.IGNORECASE)
    body_match = re.search(r"BODY:\s*\n([\s\S]+)", raw, re.IGNORECASE)

    subject = subject_match.group(1).strip() if subject_match else ""
    body = body_match.group(1).strip() if body_match else raw.strip()

    return subject, body


# ── Main public function ──────────────────────────────────────────────────────

def generate_draft(
    account_name: str,
    signal: str,
    risk_score: float = 0.5,
    days_inactive: int = 0,
    grounded_context: str = "",
) -> dict:
    """
    Generate a recovery email draft for an account.

    Returns a dict with keys:
        subject       — email subject line
        body          — email body
        framework     — psychological framework name (from _SIGNAL_TO_FRAMEWORK)
        model_used    — which model actually generated it
        prompt_version — "v1" (from the # Version comment in the .md file)
        latency_ms    — time taken in milliseconds
        source        — "llm" | "fallback"

    Never raises — any failure triggers the fallback path.
    """
    try:
        signal_enum = Signal(signal)
    except ValueError:
        logger.warning("Unknown signal %r — falling back to usage_drop", signal)
        signal_enum = Signal.USAGE_DROP

    framework = _SIGNAL_TO_FRAMEWORK[signal_enum]
    start_ms = time.monotonic()

    # ── Try LLM call ──────────────────────────────────────────────────────────
    has_valid_groq_key = bool(
        settings.groq_api_key
        and not settings.groq_api_key.startswith("test-")
        and settings.groq_api_key not in ("", "your_groq_api_key_here", "dummy", "none")
    )

    use_ollama = settings.llm_provider == "ollama"
    model_name = settings.ollama_model if use_ollama else settings.draft_model
    if has_valid_groq_key or use_ollama:
        try:
            import os

            import litellm

            if has_valid_groq_key:
                # LiteLLM reads the provider key from the environment.
                os.environ["GROQ_API_KEY"] = settings.groq_api_key

            prompt = _load_prompt(signal_enum, account_name, risk_score, days_inactive)
            if grounded_context:
                prompt = f"{prompt}\n\n{grounded_context}"

            response = litellm.completion(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=settings.draft_max_tokens,
                temperature=0.7,
            )

            raw_text = response.choices[0].message.content or ""
            subject, body = _parse_llm_response(raw_text)
            latency_ms = round((time.monotonic() - start_ms) * 1000)

            logger.info(
                "Draft generated: account=%s signal=%s model=%s latency_ms=%s",
                account_name,
                signal,
                model_name,
                latency_ms,
            )

            return {
                "subject": subject or f"Following up on {account_name}",
                "body": body,
                "framework": framework,
                "model_used": model_name,
                "prompt_version": "v1",
                "latency_ms": latency_ms,
                "source": "llm",
            }

        except Exception as exc:
            logger.warning(
                "LLM call failed for model=%s (falling back to template): %s",
                model_name,
                str(exc),
            )

    # ── Fallback: render prompt as structured template ────────────────────────
    # The fallback is not a hardcoded string — it loads the same .md file and
    # returns the filled template as context for the reviewer. This way the AE
    # always sees the relevant framework + variables, even without a live LLM.
    latency_ms = round((time.monotonic() - start_ms) * 1000)

    try:
        prompt = _load_prompt(signal_enum, account_name, risk_score, days_inactive)
        fallback_body = (
            f"[Draft generation unavailable — LLM key not set or provider error]\n\n"
            f"Framework: {framework}\n"
            f"Account: {account_name} | Risk: {risk_score:.0%} | "
            f"Days inactive: {days_inactive}\n\n"
            f"Prompt template loaded from: agents/prompts/"
            f"{_SIGNAL_TO_PROMPT_FILE[signal_enum]}\n\n"
            f"Configure GROQ_API_KEY in .env to enable live generation."
        )
    except Exception:
        fallback_body = f"Draft unavailable. Signal: {signal}. Account: {account_name}."

    logger.info(
        "Draft fallback used: account=%s signal=%s reason=no_llm_key_or_error",
        account_name,
        signal,
    )

    return {
        "subject": f"[Template] {framework} — {account_name}",
        "body": fallback_body,
        "framework": framework,
        "model_used": "fallback-template",
        "prompt_version": "v1",
        "latency_ms": latency_ms,
        "source": "fallback",
    }
