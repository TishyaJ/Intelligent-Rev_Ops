"""
Analyst Agent — churn risk scoring and ML pipeline.

The agent definition wraps CrewAI; the ChurnScoringPipeline is a standalone
scikit-learn class that can be used independently of the agent.

Model configuration comes from settings — never hardcoded.
"""

from crewai import Agent
import pandas as pd

from api.core.config import settings


class AnalystAgentBuilder:
    @staticmethod
    def build_agent() -> Agent:
        return Agent(
            role="RevOps Intelligence Analyst",
            goal=(
                "Detect competitor mentions and churn signals in client telemetry "
                "and email threads. Produce a structured risk context for the "
                "Copywriter agent."
            ),
            backstory=(
                "An analytical engine trained on B2B SaaS usage metrics, "
                "BERT sentiment models, and structured CRM telemetry. "
                "You are precise, data-driven, and never speculate."
            ),
            verbose=False,  # Set to True locally when debugging agent reasoning
            llm=settings.draft_model,
        )


class ChurnScoringPipeline:
    """
    Trains a RandomForestClassifier on telemetry CSV data and scores accounts.

    This is a simple, honest implementation:
    - Trained on synthetic data with known distribution
    - Three input features: CMRR, support velocity, days since login
    - Returns churn probability (0.0 to 1.0)

    In production, this would be trained offline and loaded from a saved model
    artifact, not retrained on every server start.
    """

    FEATURE_COLUMNS = ["CMRR_mean", "support_ticket_velocity", "days_since_last_login"]
    LABEL_COLUMN = "churn_risk"

    def __init__(self):
        from sklearn.ensemble import RandomForestClassifier
        self.model = RandomForestClassifier(n_estimators=100, random_state=42)
        self._trained = False

    def train(self, data_path: str) -> None:
        df = pd.read_csv(data_path)

        # Validate expected columns are present before training
        missing = set(self.FEATURE_COLUMNS + [self.LABEL_COLUMN]) - set(df.columns)
        if missing:
            raise ValueError(f"Missing columns in training data: {missing}")

        X = df[self.FEATURE_COLUMNS]
        y = df[self.LABEL_COLUMN]
        self.model.fit(X, y)
        self._trained = True

    def predict_risk(self, features: list) -> float:
        """
        Predict churn probability for a single account.

        Args:
            features: [cmrr, support_ticket_velocity, days_since_last_login]

        Returns:
            float: probability of churn (0.0 = low risk, 1.0 = high risk)
        """
        if not self._trained:
            raise RuntimeError("Model has not been trained. Call train() first.")

        X = pd.DataFrame([features], columns=self.FEATURE_COLUMNS)
        return float(self.model.predict_proba(X)[0][1])

    def predict_batch(self, df: pd.DataFrame) -> list[float]:
        """
        Vectorized churn prediction across an entire DataFrame.
        """
        if not self._trained:
            raise RuntimeError("Model has not been trained. Call train() first.")

        X = df[self.FEATURE_COLUMNS]
        return [float(p[1]) for p in self.model.predict_proba(X)]
