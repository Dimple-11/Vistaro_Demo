"""Autopilot Goal Planner (LangGraph-style deterministic task graph).

Turns a plain-language goal (e.g. "get 50 qualified leads this month") into
an editable task graph with agent, input, dependencies, expected output, and risk level.
"""
from __future__ import annotations

from typing import Any, TypedDict

from sqlalchemy.orm import Session

from app.gateway.llm import llm_gateway


class PlannedTask(TypedDict):
    temp_id: str
    title: str
    agent_name: str
    input_payload: dict[str, Any]
    depends_on: list[str]
    expected_output: str
    risk_level: str


def plan_goal(
    db: Session | None,
    *,
    workspace_id: str | None,
    goal_title: str,
    target_metric: str = "qualified_leads",
    target_value: int = 50,
    deadline_days: int = 30,
) -> list[PlannedTask]:
    """Generate a coordinated multi-agent task graph for a business goal."""
    # Route planning summary through the single LiteLLM gateway for token/cost accounting
    llm_gateway.generate(
        db=db,
        workspace_id=workspace_id,
        prompt=(
            f"Create a coordinated plan for goal: '{goal_title}' "
            f"(target: {target_value} {target_metric} in {deadline_days} days)."
        ),
        system_prompt="You are Vistaro's Autopilot Goal Agent.",
        task="goal_plan",
    )

    return [
        {
            "temp_id": "t1_clarity_brand",
            "title": "Verify approved brand profile & messaging rules",
            "agent_name": "Clarity Brand Audit",
            "input_payload": {"goal": goal_title, "check_voice": True},
            "depends_on": [],
            "expected_output": "Approved brand voice, keywords, and visual rules for all agents",
            "risk_level": "low",
        },
        {
            "temp_id": "t2_clarity_visibility",
            "title": "Check AI visibility gaps for buyer questions",
            "agent_name": "AI Visibility Agent",
            "input_payload": {"goal": goal_title, "platforms": ["chatgpt", "gemini", "perplexity", "google_ai_overviews"]},
            "depends_on": ["t1_clarity_brand"],
            "expected_output": "Per-platform mention rates and top content gap brief",
            "risk_level": "low",
        },
        {
            "temp_id": "t3_muse_content",
            "title": f"Draft campaign posts & emails for '{goal_title}'",
            "agent_name": "Muse Content Agent",
            "input_payload": {"goal": goal_title, "languages": ["en", "hinglish"], "variants": 2},
            "depends_on": ["t1_clarity_brand", "t2_clarity_visibility"],
            "expected_output": "Draft campaign content checked against Clarity brand profile",
            "risk_level": "medium",
        },
        {
            "temp_id": "t4_sentinel_approve",
            "title": "Request owner approval for campaign content & sequence",
            "agent_name": "Sentinel",
            "input_payload": {"action": "publish_content", "requires_human_approval": True},
            "depends_on": ["t3_muse_content"],
            "expected_output": "Signed approval covering exact wording and schedule",
            "risk_level": "high",
        },
        {
            "temp_id": "t5_lead_nurture",
            "title": f"Capture, score & nurture up to {target_value} {target_metric}",
            "agent_name": "Lead Nurture Agent",
            "input_payload": {"target_value": target_value, "target_metric": target_metric, "channel": "email"},
            "depends_on": ["t4_sentinel_approve"],
            "expected_output": "Scored leads, approved follow-up sequence, and booked calls",
            "risk_level": "high",
        },
        {
            "temp_id": "t6_orbit_report",
            "title": "Compile Orbit progress report & next step",
            "agent_name": "Autopilot Goal Agent",
            "input_payload": {"target_value": target_value, "deadline_days": deadline_days},
            "depends_on": ["t5_lead_nurture"],
            "expected_output": "Funnel summary (content → leads → orders) and adjustment suggestion",
            "risk_level": "low",
        },
    ]
