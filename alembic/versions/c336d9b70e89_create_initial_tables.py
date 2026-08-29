"""create_initial_tables

Revision ID: c336d9b70e89
Revises:
Create Date: 2026-08-02

Creates four tables for the core RevOps AI workflow:
  accounts       — monitored B2B accounts
  events         — inbound churn signals
  drafts         — AI-generated email drafts
  hitl_decisions — human AE approve/reject decisions
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c336d9b70e89"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── accounts ──────────────────────────────────────────────────────────────
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("hubspot_company_id", sa.String(100), nullable=True, unique=True),
        sa.Column("source", sa.String(30), nullable=False, server_default="manual"),
        sa.Column("domain", sa.String(255), nullable=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("tier", sa.String(50), nullable=False, server_default="Mid-Market"),
        sa.Column("cmrr", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("risk_score", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("signal", sa.String(50), nullable=False, server_default="usage_drop"),
        sa.Column("tone", sa.String(50), nullable=True),
        sa.Column("days_since_login", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("support_ticket_velocity", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("adoption_score", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("cmrr_trend", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("has_competitor_signal", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("has_champion_signal", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_accounts_hubspot_company_id", "accounts", ["hubspot_company_id"])

    # ── events ────────────────────────────────────────────────────────────────
    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=True),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("signal", sa.String(50), nullable=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="received"),
        sa.Column("entities_masked", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ner_backend", sa.String(100), nullable=True),
        sa.Column("nli_backend", sa.String(100), nullable=True),
        sa.Column("raw_payload", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(), server_default=sa.func.now()),
    )

    # ── drafts ────────────────────────────────────────────────────────────────
    op.create_table(
        "drafts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("events.id"), nullable=False),
        sa.Column("account_name", sa.String(200), nullable=False),
        sa.Column("signal", sa.String(50), nullable=False),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("framework", sa.String(100), nullable=False),
        sa.Column("model_used", sa.String(200), nullable=False, server_default="fallback-template"),
        sa.Column("prompt_version", sa.String(50), nullable=False, server_default="v1"),
        sa.Column("status", sa.String(50), nullable=False, server_default="pending"),
        sa.Column("generated_at", sa.DateTime(), server_default=sa.func.now()),
    )

    # ── hitl_decisions ────────────────────────────────────────────────────────
    op.create_table(
        "hitl_decisions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "draft_id",
            sa.Integer(),
            sa.ForeignKey("drafts.id"),
            nullable=False,
        ),
        sa.Column("decision", sa.String(50), nullable=False),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("reviewer", sa.String(200), nullable=True),
        sa.Column("decided_at", sa.DateTime(), server_default=sa.func.now()),
    )

    op.create_table(
        "outbound_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("draft_id", sa.Integer(), sa.ForeignKey("drafts.id"), nullable=False, unique=True),
        sa.Column("provider", sa.String(50), nullable=False, server_default="resend"),
        sa.Column("status", sa.String(50), nullable=False, server_default="pending"),
        sa.Column("provider_message_id", sa.String(255), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    """Drop tables in reverse dependency order."""
    op.drop_table("outbound_messages")
    op.drop_table("hitl_decisions")
    op.drop_table("drafts")
    op.drop_table("events")
    op.drop_table("accounts")
