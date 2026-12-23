"""Connected campaign helpers: funnel attribution, pace check, and task state rules."""
from __future__ import annotations

from typing import Any


def compute_funnel_report(
    *,
    content_count: int,
    approved_count: int,
    published_count: int,
    leads_count: int,
    qualified_count: int,
    booked_count: int,
    target_value: int,
    days_elapsed: int = 10,
    deadline_days: int = 30,
) -> dict[str, Any]:
    progress_pct = round(min(100.0, (qualified_count / target_value) * 100), 1) if target_value > 0 else 0.0
    expected_pct = round(min(100.0, (max(1, days_elapsed) / max(1, deadline_days)) * 100), 1)
    behind_pace = progress_pct < (expected_pct - 10)

    suggestion = (
        f"You are at {qualified_count}/{target_value} qualified leads ({progress_pct}% vs {expected_pct}% time elapsed). "
        "Consider publishing 2 extra Hinglish short-form hooks and following up warm leads within 2 hours."
        if behind_pace
        else f"On track at {qualified_count}/{target_value} qualified leads ({progress_pct}%). Keep approving scheduled follow-ups on time."
    )

    return {
        "funnel": {
            "content_created": content_count,
            "content_approved": approved_count,
            "content_published": published_count,
            "leads_captured": leads_count,
            "leads_qualified": qualified_count,
            "calls_booked": booked_count,
        },
        "progress": {
            "current": qualified_count,
            "target": target_value,
            "percent": progress_pct,
            "expected_percent": expected_pct,
            "behind_pace": behind_pace,
        },
        "suggested_adjustment": suggestion,
    }


VALID_TASK_TRANSITIONS: dict[str, set[str]] = {
    "retry": {"failed", "cancelled"},
    "cancel": {"pending", "running", "waiting_approval", "failed"},
    "resume": {"cancelled", "failed", "pending"},
}


def can_transition_task(action: str, current_status: str) -> bool:
    return current_status in VALID_TASK_TRANSITIONS.get(action, set())
