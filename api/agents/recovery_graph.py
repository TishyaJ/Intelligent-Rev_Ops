"""LangGraph control plane for the recovery-draft workflow.

The graph deliberately has no sending tool.  It can assess, research, plan,
write, critique, and propose a draft; a human still approves dispatch through
the normal API.  Every node returns only small, non-sensitive state summaries.
"""

from __future__ import annotations

import asyncio
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from api.services.llm_service import generate_draft


class RecoveryState(TypedDict):
    account_name: str
    signal: str
    risk_score: float
    days_since_login: int
    autonomy_mode: str
    grounded_context: str
    retrieval_sources: list[dict[str, str | int | None]]
    priority: str
    research_summary: str
    plan_summary: str
    draft: dict[str, Any]
    critic_status: str
    critic_summary: str
    policy_decision: str
    action_proposal: dict[str, str]
    steps: list[dict[str, str]]


def _step(state: RecoveryState, name: str, summary: str, status: str = "completed") -> list[dict[str, str]]:
    return [*state.get("steps", []), {"node_name": name, "status": status, "summary": summary}]


async def triage(state: RecoveryState) -> dict[str, Any]:
    score = state["risk_score"]
    priority = "high" if score >= 0.75 else "medium" if score >= 0.5 else "low"
    return {"priority": priority, "steps": _step(state, "triage", f"Assigned {priority} priority from risk score.")}


async def research(state: RecoveryState) -> dict[str, Any]:
    sources = state.get("retrieval_sources", [])
    summary = (
        f"Account context: signal={state['signal']}, inactive_days={state['days_since_login']}. "
        f"Retrieved {len(sources)} trusted knowledge source(s)."
    )
    return {"research_summary": summary, "steps": _step(state, "research", summary)}


async def plan(state: RecoveryState) -> dict[str, Any]:
    plan = f"Prepare a concise {state['signal']} recovery draft for a {state['priority']} priority account."
    return {"plan_summary": plan, "steps": _step(state, "plan", plan)}


async def write(state: RecoveryState) -> dict[str, Any]:
    draft = await asyncio.to_thread(
        generate_draft,
        state["account_name"],
        state["signal"],
        state["risk_score"],
        state["days_since_login"],
        state["grounded_context"],
    )
    return {"draft": draft, "steps": _step(state, "write", f"Generated draft using {draft['model_used']}.")}


async def critic(state: RecoveryState) -> dict[str, Any]:
    draft = state["draft"]
    forbidden_claims = ("guarantee", "guaranteed", "legal advice", "refund")
    text = f"{draft.get('subject', '')} {draft.get('body', '')}".lower()
    blocked = not draft.get("subject") or not draft.get("body") or any(term in text for term in forbidden_claims)
    status = "blocked" if blocked else "passed"
    summary = "Draft requires revision before review." if blocked else "Draft has required fields and passed basic claim checks."
    return {
        "critic_status": status,
        "critic_summary": summary,
        "steps": _step(state, "critic", summary, status),
    }


async def policy_gate(state: RecoveryState) -> dict[str, Any]:
    if state["critic_status"] != "passed":
        decision, risk = "blocked_by_critic", "high"
    else:
        # Email dispatch is intentionally never an autonomous action.
        decision, risk = "requires_human_approval", "medium"
    proposal = {
        "action_type": "create_recovery_draft",
        "risk_level": risk,
        "policy_decision": decision,
        "payload_summary": "Recovery-email draft proposed; no email was sent.",
    }
    return {
        "policy_decision": decision,
        "action_proposal": proposal,
        "steps": _step(state, "policy_gate", f"Action decision: {decision}.")
    }


def build_recovery_graph():
    graph = StateGraph(RecoveryState)
    graph.add_node("triage", triage)
    graph.add_node("research", research)
    graph.add_node("plan", plan)
    graph.add_node("write", write)
    graph.add_node("critic", critic)
    graph.add_node("policy_gate", policy_gate)
    graph.add_edge(START, "triage")
    graph.add_edge("triage", "research")
    graph.add_edge("research", "plan")
    graph.add_edge("plan", "write")
    graph.add_edge("write", "critic")
    graph.add_edge("critic", "policy_gate")
    graph.add_edge("policy_gate", END)
    return graph.compile()


recovery_graph = build_recovery_graph()


async def run_recovery_graph(**inputs: Any) -> RecoveryState:
    """Execute the deterministic state graph for one recovery request."""
    return await recovery_graph.ainvoke({**inputs, "steps": []})
