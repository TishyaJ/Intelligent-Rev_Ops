import logging
from crewai.flow.flow import Flow, start, listen, or_
from crewai.flow.human_feedback import human_feedback, HumanFeedbackResult
from crewai import Task, Crew

from agents.analyst_agent import AnalystAgentBuilder
from agents.copywriter_agent import CopywriterAgentBuilder
from api.core.config import settings
from models.ner_extractor import anonymize
from models.sentiment_nli import classify_intent, map_to_signal

logger = logging.getLogger(__name__)


class RevenueRecoveryFlow(Flow):
    """
    Orchestrates the end-to-end RevOps recovery workflow:
    1. analyze_account_health: Evaluates telemetry and raw email text using ML & NLP.
    2. draft_recovery_play: Uses Copywriter Agent to draft email.
    3. review_loop: Human-In-The-Loop gate with self-healing revision loop.
    4. execute_campaign / abort_campaign: Handles approved or rejected outcomes.
    """

    @start()
    def analyze_account_health(self):
        """
        Evaluate account health and signals dynamically from flow state.
        Uses NER anonymization and NLI classification if email text is present.
        """
        account_name = self.state.get("account_name", "Target Account")
        cmrr = self.state.get("cmrr", 3000.0)
        days_since_login = self.state.get("days_since_login", 0)
        raw_email = self.state.get("raw_email_text")

        risk_context_parts = [
            f"Account: {account_name}",
            f"Current CMRR: ${cmrr:,.2f}",
            f"Days Inactive: {days_since_login}",
        ]

        if raw_email:
            # 1. Anonymize PII locally
            clean_email, entities = anonymize(raw_email)
            if entities:
                risk_context_parts.append(f"PII Entities Masked: {len(entities)}")

            # 2. Classify intent from clean text
            nli_result = classify_intent(clean_email)
            dominant_signal = nli_result.get("dominant_signal", "general inquiry")
            signal_key = map_to_signal(dominant_signal)
            risk_context_parts.append(f"Detected Intent: {dominant_signal} (Signal: {signal_key})")
        else:
            signal_key = self.state.get("signal", "usage_drop")
            risk_context_parts.append(f"Signal: {signal_key}")

        context_summary = " | ".join(risk_context_parts)
        logger.info("account_health_analyzed", context=context_summary)
        self.state["context_summary"] = context_summary
        return context_summary

    @listen("analyze_account_health")
    def draft_recovery_play(self, context):
        logger.info("Drafting recovery play for context: %s", context)
        copywriting_agent = CopywriterAgentBuilder.build_agent()
        drafting_task = Task(
            description=f"Draft a concise B2B recovery email based on this account context: {context}",
            expected_output="A well-crafted recovery email addressing the risk context adhering to prompt constraints.",
            agent=copywriting_agent,
        )
        crew = Crew(agents=[copywriting_agent], tasks=[drafting_task])
        draft = crew.kickoff()
        self.state["current_draft"] = str(draft)
        return self.state["current_draft"]

    # HITL Gate: Interprets free-form human feedback into discrete routing states
    @human_feedback(
        message="Review the AI-drafted recovery email. Do you approve, reject, or need specific revisions?",
        emit=["approved", "rejected", "needs_revision"],
        llm=settings.draft_model,
        default_outcome="needs_revision",
    )
    # The or_ operator enables the self-healing revision loop
    @listen(or_("draft_recovery_play", "needs_revision"))
    def review_loop(self, context):
        if isinstance(context, HumanFeedbackResult):
            logger.info("Refining draft based on AE feedback: %s", context.feedback)
            copywriting_agent = CopywriterAgentBuilder.build_agent()
            revision_task = Task(
                description=(
                    f"Revise this draft: {self.state.get('current_draft', '')}. "
                    f"Human feedback to apply: {context.feedback}"
                ),
                expected_output="A revised version of the email meeting all constraints.",
                agent=copywriting_agent,
            )
            crew = Crew(agents=[copywriting_agent], tasks=[revision_task])
            revised_draft = crew.kickoff()
            self.state["current_draft"] = str(revised_draft)
            return self.state["current_draft"]

        return self.state.get("current_draft", "")

    @listen("approved")
    def execute_campaign(self, result: HumanFeedbackResult):
        logger.info("Approval received from Account Executive: %s", result.feedback)
        # Stage email in CRM (stub for safe production)
        self.state["status"] = "approved"

    @listen("rejected")
    def abort_campaign(self, result: HumanFeedbackResult):
        logger.info("Draft rejected by Account Executive. Reason: %s", result.feedback)
        self.state["status"] = "rejected"


if __name__ == "__main__":
    flow = RevenueRecoveryFlow()
    flow.kickoff()
