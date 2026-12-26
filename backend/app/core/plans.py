"""Single source of truth for Vistaro Muse plan tiers, budgets, and quotas."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlanLimits:
    code: str
    name: str
    monthly_price_inr: int
    included_tokens: int
    included_points: int
    monthly_llm_budget_usd: float
    daily_autopilot_posts: int
    max_social_accounts: int
    description: str


PLANS: dict[str, PlanLimits] = {
    "free": PlanLimits(
        code="free",
        name="Free",
        monthly_price_inr=0,
        included_tokens=25_000,
        included_points=50,
        monthly_llm_budget_usd=1.0,
        daily_autopilot_posts=1,
        max_social_accounts=1,
        description="Explore Muse with starter credits and manual review.",
    ),
    "starter": PlanLimits(
        code="starter",
        name="Starter",
        monthly_price_inr=499,
        included_tokens=100_000,
        included_points=250,
        monthly_llm_budget_usd=10.0,
        daily_autopilot_posts=3,
        max_social_accounts=3,
        description="For solo founders and creators publishing consistently.",
    ),
    "growth": PlanLimits(
        code="growth",
        name="Growth",
        monthly_price_inr=1_499,
        included_tokens=500_000,
        included_points=1_200,
        monthly_llm_budget_usd=30.0,
        daily_autopilot_posts=10,
        max_social_accounts=10,
        description="For growing brands running multi-channel campaigns and video.",
    ),
    "scale": PlanLimits(
        code="scale",
        name="Scale",
        monthly_price_inr=2_999,
        included_tokens=1_000_000,
        included_points=3_000,
        monthly_llm_budget_usd=100.0,
        daily_autopilot_posts=25,
        max_social_accounts=25,
        description="For high-volume teams and agencies managing multiple product lines.",
    ),
}

# Illustrative default Muse Points cost per action (server-authoritative)
POINTS_COST_CATALOG: dict[str, int] = {
    "ai_image_standard": 5,
    "ai_image_hd": 10,
    "ai_video_clip_5s": 30,
    "ai_video_clip_10s": 55,
    "attention_wizard_audio": 10,
    "attention_wizard_render": 40,
    "voice_memo_transcription": 5,
}


def get_plan_limits(plan_code: str | None) -> PlanLimits:
    return PLANS.get((plan_code or "free").lower(), PLANS["free"])


def get_points_cost(action_code: str) -> int:
    if action_code not in POINTS_COST_CATALOG:
        raise ValueError(f"Unknown billable Muse action: {action_code}")
    return POINTS_COST_CATALOG[action_code]
