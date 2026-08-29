"""
Domain enumerations — the single source of truth for all categorical values.

Using Python StrEnum (3.11+) means the values serialize to plain strings
in JSON/database but are validated as typed constants in code.
If you add a new signal type, add it here first, then update the prompt
template directory and the NLI signal map in models/sentiment_nli.py.
"""

from enum import StrEnum


class Signal(StrEnum):
    """
    Internal signal taxonomy — what kind of churn risk is this account showing?

    These values are stored in the database and returned by the API.
    Changing a value here is a breaking change — add a DB migration.
    """
    USAGE_DROP = "usage_drop"    # Feature engagement declined significantly
    CHAMPION = "champion"        # Key contact inactive / departed
    COMPETITOR = "competitor"    # Competitor mentioned in email or CRM notes
    PAYMENT = "payment"          # Invoice overdue / DSO spike


class DraftStatus(StrEnum):
    """Lifecycle of a generated draft through the HITL review process."""
    PENDING = "pending"          # Awaiting human review
    APPROVED = "approved"        # AE approved — ready for CRM staging
    REJECTED = "rejected"        # AE rejected — draft discarded
    REVISED = "revised"          # AE requested revision — new draft generated


class EventStatus(StrEnum):
    """Processing state of an inbound webhook event."""
    RECEIVED = "received"        # Persisted to DB, background task not started yet
    PROCESSING = "processing"    # NER + NLI running
    COMPLETED = "completed"      # Signal extracted, ready for draft generation
    FAILED = "failed"            # Processing error — check logs


class DecisionOutcome(StrEnum):
    """The three outcomes an AE can give to a draft (matches CrewAI HITL states)."""
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_REVISION = "needs_revision"
