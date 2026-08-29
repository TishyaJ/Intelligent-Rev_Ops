"""
Copywriter Agent — recovery email drafting via CrewAI.

The agent's psychological framework rules live in agents/prompts/*.md files,
not in the backstory string. The backstory here is a high-level description of
the agent's role; the specific per-signal instructions are in the prompt files.

Model configuration comes from settings — never hardcoded.
"""

from crewai import Agent

from api.core.config import settings


class CopywriterAgentBuilder:
    @staticmethod
    def build_agent() -> Agent:
        return Agent(
            role="B2B Sales Strategist",
            goal=(
                "Draft psychologically precise recovery emails that open a "
                "conversation without pressure. Apply the correct framework "
                "based on the signal type."
            ),
            backstory=(
                "An expert in behavioral economics and enterprise sales psychology. "
                "You draw on Chris Voss negotiation techniques — Labeling, Mirroring, "
                "and Calibrated Questions. "
                "Your rules: never pitch features, never use generic language, "
                "never send anything without human review. "
                "Specific framework rules are provided per task in the task description."
            ),
            verbose=False,
            llm=settings.draft_model,
        )
