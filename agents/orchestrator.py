"""CrewAI Flow used by the live webhook-to-draft recovery workflow.

The Flow is deliberately deterministic: it coordinates specialist stages but
does not autonomously send email, modify a CRM, or wait for terminal input.
Those external actions remain behind the FastAPI Human-in-the-Loop endpoints.
"""

from __future__ import annotations

import logging
from typing import Any

from crewai.flow.flow import Flow, listen, start

from api.core.enums import Signal
from api.services.llm_service import generate_draft

logger = logging.getLogger(__name__)

_SUPPORTED_SIGNALS = {signal.value for signal in Signal}


class RevenueRecoveryFlow(Flow):
    """Coordinate signal analysis, strategy selection, and draft generation.

    Input is already privacy-safe: webhook processing anonymizes free-text
    messages locally before passing only a normalized signal into this Flow.
    The final output is a draft dictionary that the API persists as `pending`.
    """

    @start()
    def analyze_account_health(self) -> dict[str, Any]:
        """Analyst stage: validate the normalized signal and account context."""
        signal = str(self.state.get("signal", Signal.USAGE_DROP.value))
        if signal not in _SUPPORTED_SIGNALS:
            logger.warning("Unknown signal %r; using usage_drop", signal)
            signal = Signal.USAGE_DROP.value

        context = {
            "account_name": str(self.state.get("account_name", "Target Account")),
            "signal": signal,
            "risk_score": float(self.state.get("risk_score", 0.5)),
            "days_since_login": int(self.state.get("days_since_login", 0)),
        }
        self.state["account_context"] = context
        logger.info(
            "crewai_analyst_completed account=%s signal=%s risk=%.2f",
            context["account_name"],
            context["signal"],
            context["risk_score"],
        )
        return context

    @listen(analyze_account_health)
    def select_recovery_strategy(self, context: dict[str, Any]) -> dict[str, Any]:
        """Planner stage: select the signal-specific, versioned recovery prompt."""
        plan = {
            **context,
            "prompt_owner": "recovery-copywriter",
            "requires_human_approval": True,
        }
        self.state["recovery_plan"] = plan
        logger.info("crewai_planner_completed signal=%s", plan["signal"])
        return plan

    @listen(select_recovery_strategy)
    def draft_recovery_email(self, plan: dict[str, Any]) -> dict[str, Any]:
        """Copywriter stage: generate a draft through the audited LLM service."""
        draft = generate_draft(
            account_name=plan["account_name"],
            signal=plan["signal"],
            risk_score=plan["risk_score"],
            days_inactive=plan["days_since_login"],
        )
        self.state["draft"] = draft
        logger.info(
            "crewai_copywriter_completed signal=%s source=%s",
            plan["signal"],
            draft["source"],
        )
        return draft
