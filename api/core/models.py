"""
SQLAlchemy ORM models.

Four tables cover the core workflow:
  Account    — a monitored B2B account (synced from CRM / telemetry)
  Event      — an inbound signal (webhook or scheduled sweep)
  Draft      — an AI-generated email draft, linked to an Event
  HitlDecision — the human's approve / reject / revise response for a Draft
  AgentRun / AgentStep / ActionProposal — an auditable LangGraph execution trace

All primary keys are auto-incrementing integers (simple, transparent in logs).
Timestamps default to the database server clock (no timezone issues in SQLite tests).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Account(Base):
    """A monitored B2B account. Populated from telemetry CSV or CRM sync."""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hubspot_company_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True, index=True
    )
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    tier: Mapped[str] = mapped_column(String(50), nullable=False, default="Mid-Market")
    cmrr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    signal: Mapped[str] = mapped_column(String(50), nullable=False, default="usage_drop")
    tone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    days_since_login: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    support_ticket_velocity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    adoption_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    cmrr_trend: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    has_competitor_signal: Mapped[bool] = mapped_column(Integer, nullable=False, default=False)
    has_champion_signal: Mapped[bool] = mapped_column(Integer, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    events: Mapped[list[Event]] = relationship("Event", back_populates="account")

    def __repr__(self) -> str:
        return f"<Account id={self.id} name={self.name!r} risk={self.risk_score:.2f}>"


class Event(Base):
    """
    An inbound churn signal.
    Created when a webhook arrives (HubSpot, Segment) or during a nightly sweep.
    """

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("accounts.id"), nullable=True
    )
    # e.g. "feature_usage_dropped", "champion_inactive", "competitor_mention"
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    # Mapped signal from the NLI classifier: "usage_drop" | "champion" | "competitor" | "payment"
    signal: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Processing status: "received" → "processing" → "completed" | "failed"
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="received")
    # How many PII entities were masked (0 if no raw_email_text)
    entities_masked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Which NER backend ran: "spaCy en_core_web_sm" | "regex fallback"
    ner_backend: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Which NLI backend ran: "huggingface" | "keyword_heuristic"
    nli_backend: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Raw payload stored for debugging (never contains unmasked PII after processing)
    raw_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    account: Mapped[Account | None] = relationship("Account", back_populates="events")
    drafts: Mapped[list[Draft]] = relationship("Draft", back_populates="event")

    def __repr__(self) -> str:
        return f"<Event id={self.id} type={self.event_type!r} status={self.status!r}>"


class Draft(Base):
    """
    An AI-generated recovery email draft.
    Always linked to an Event. Never auto-sent — must go through HITL.
    """

    __tablename__ = "drafts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(Integer, ForeignKey("events.id"), nullable=False)
    account_name: Mapped[str] = mapped_column(String(200), nullable=False)
    signal: Mapped[str] = mapped_column(String(50), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # Psychological framework applied: "Usage Drop" | "Champion Leaves" | "Competitor"
    framework: Mapped[str] = mapped_column(String(100), nullable=False)
    # Which model generated this: "groq/llama-3.1-8b-instant" | "fallback-template"
    model_used: Mapped[str] = mapped_column(String(200), nullable=False, default="fallback-template")
    # Prompt version tag so you can track which prompt produced which drafts
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False, default="v1")
    # Draft review status: "pending" → "approved" | "rejected" | "revised"
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    generated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    event: Mapped[Event] = relationship("Event", back_populates="drafts")
    # Decisions are append-only.  A draft can be revised several times before
    # its final approval or rejection, and retaining every step is essential
    # for an honest audit trail.
    decisions: Mapped[list[HitlDecision]] = relationship(
        "HitlDecision", back_populates="draft", order_by="HitlDecision.decided_at"
    )
    outbound_message: Mapped[OutboundMessage | None] = relationship(
        "OutboundMessage", back_populates="draft", uselist=False
    )

    def __repr__(self) -> str:
        return f"<Draft id={self.id} signal={self.signal!r} status={self.status!r}>"


class AgentRun(Base):
    """One stateful agent workflow execution, independent of the UI session."""

    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("accounts.id"), nullable=True)
    event_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("events.id"), nullable=True)
    trigger: Mapped[str] = mapped_column(String(50), nullable=False)
    autonomy_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="recommend")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="running")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    steps: Mapped[list[AgentStep]] = relationship(
        "AgentStep", back_populates="run", order_by="AgentStep.id", cascade="all, delete-orphan"
    )
    proposals: Mapped[list[ActionProposal]] = relationship(
        "ActionProposal", back_populates="run", order_by="ActionProposal.id", cascade="all, delete-orphan"
    )


class AgentStep(Base):
    """A redacted summary of one LangGraph node's input and output."""

    __tablename__ = "agent_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("agent_runs.id"), nullable=False, index=True)
    node_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="completed")
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    run: Mapped[AgentRun] = relationship("AgentRun", back_populates="steps")


class ActionProposal(Base):
    """A proposed action; execution is separately gated by human approval."""

    __tablename__ = "action_proposals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("agent_runs.id"), nullable=False, index=True)
    action_type: Mapped[str] = mapped_column(String(100), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(30), nullable=False)
    policy_decision: Mapped[str] = mapped_column(String(100), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    payload_summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    run: Mapped[AgentRun] = relationship("AgentRun", back_populates="proposals")


class KnowledgeDocument(Base):
    """A human-curated source that may be retrieved as LLM context.

    Documents are deliberately separate from CRM/event data. They are treated as
    untrusted text at prompt-construction time, even when an operator adds them.
    """

    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="trusted")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class HitlDecision(Base):
    """
    The human Account Executive's decision on a Draft.

    This is the most important table for future model improvement:
    every approve/reject/revise with free-text feedback is a training signal.
    """

    __tablename__ = "hitl_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    draft_id: Mapped[int] = mapped_column(Integer, ForeignKey("drafts.id"), nullable=False)
    # "approved" | "rejected" | "revised"
    decision: Mapped[str] = mapped_column(String(50), nullable=False)
    # Free-text AE feedback — the raw signal for future fine-tuning
    feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    # AE identifier (email or user ID from auth — stub for now)
    reviewer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    draft: Mapped[Draft] = relationship("Draft", back_populates="decisions")

    def __repr__(self) -> str:
        return f"<HitlDecision draft_id={self.draft_id} decision={self.decision!r}>"


class OutboundMessage(Base):
    """One delivery attempt for an approved draft; recipient addresses are never stored."""

    __tablename__ = "outbound_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    draft_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("drafts.id"), nullable=False, unique=True
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False, default="resend")
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    draft: Mapped[Draft] = relationship("Draft", back_populates="outbound_message")
