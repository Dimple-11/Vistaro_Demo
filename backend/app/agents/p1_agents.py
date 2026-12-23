"""P1 specialist agents: Support, Predictive/Experiment, Competitor Watch, and Business Ops."""
from __future__ import annotations

from typing import Any


AI_DISCLOSURE = "I'm Vistaro's AI assistant. "


def answer_support_question(
    *,
    question: str,
    faqs: list[dict[str, str]],
    verified_orders: list[dict[str, Any]],
    is_verified_buyer: bool,
) -> dict[str, Any]:
    """Answer only from approved FAQs and verified buyer orders; otherwise hand off."""
    q_lower = question.lower()

    # Never reveal order details without buyer email verification
    if any(k in q_lower for k in ("order", "status", "payment", "receipt", "enrolled")):
        if not is_verified_buyer:
            return {
                "answer": AI_DISCLOSURE + "To protect your privacy, please verify your buyer email before I share any order details.",
                "status": "answered_auto",
                "needs_owner_approval": False,
                "buying_interest": False,
            }
        if verified_orders:
            o = verified_orders[0]
            return {
                "answer": AI_DISCLOSURE + f"Your order {o['order_number']} is {o['status']} (₹{o['total_inr']}).",
                "status": "answered_auto",
                "needs_owner_approval": False,
                "buying_interest": False,
            }

    # Match approved FAQs
    for faq in faqs:
        words = [w for w in faq["question"].lower().split() if len(w) > 3]
        if any(w in q_lower for w in words):
            return {
                "answer": AI_DISCLOSURE + faq["answer"],
                "status": "answered_auto",
                "needs_owner_approval": False,
                "buying_interest": any(k in q_lower for k in ("buy", "join", "enroll", "price", "fee", "batch")),
            }

    # Unknown question -> hand off to human owner
    return {
        "answer": AI_DISCLOSURE + "I don't have an approved answer for that yet. A person from our team will review and reply shortly.",
        "status": "handed_off",
        "needs_owner_approval": True,
        "buying_interest": any(k in q_lower for k in ("buy", "join", "enroll", "price", "fee", "batch")),
    }


def forecast_performance(historical_reach: list[int], historical_conversions: list[int]) -> dict[str, Any]:
    if len(historical_reach) < 3:
        return {
            "reach_low": 0,
            "reach_high": 0,
            "conv_low": 0,
            "conv_high": 0,
            "confidence": "not_enough_data",
            "note": "Not enough historical data yet (need at least 3 data points).",
        }
    avg_r = sum(historical_reach) / len(historical_reach)
    avg_c = sum(historical_conversions) / len(historical_conversions)
    return {
        "reach_low": max(0, int(avg_r * 0.8)),
        "reach_high": int(avg_r * 1.25),
        "conv_low": max(0, int(avg_c * 0.7)),
        "conv_high": max(1, int(avg_c * 1.3)),
        "confidence": "medium" if len(historical_reach) >= 10 else "low",
        "note": f"Based on {len(historical_reach)} historical posts (range estimate, not a guarantee).",
    }


def evaluate_experiment(variants: list[dict[str, Any]]) -> dict[str, Any]:
    """Pick a winner only with enough sample size; otherwise return 'inconclusive'."""
    if len(variants) < 2:
        return {"status": "inconclusive", "winner_label": None, "reason": "Need at least 2 variants."}
    if any(int(v.get("impressions", 0)) < 100 for v in variants):
        return {
            "status": "inconclusive",
            "winner_label": None,
            "reason": "Not enough data (each variant needs at least 100 impressions).",
        }
    ranked = sorted(
        variants,
        key=lambda v: (int(v.get("conversions", 0)) / max(1, int(v.get("impressions", 1)))),
        reverse=True,
    )
    top_rate = ranked[0]["conversions"] / max(1, ranked[0]["impressions"])
    second_rate = ranked[1]["conversions"] / max(1, ranked[1]["impressions"])
    if (top_rate - second_rate) < 0.01:
        return {"status": "inconclusive", "winner_label": None, "reason": "Difference between variants is too small (<1%)."}
    return {
        "status": "completed",
        "winner_label": ranked[0]["label"],
        "reason": f"{ranked[0]['label']} led with {round(top_rate * 100, 1)}% vs {round(second_rate * 100, 1)}%.",
    }


def build_weekly_summary(
    *,
    low_stock_count: int,
    overdue_invoices_count: int,
    new_leads_count: int,
    orders_count: int,
) -> dict[str, Any]:
    return {
        "summary_text": (
            f"This week: {new_leads_count} new leads captured, {orders_count} orders recorded, "
            f"{low_stock_count} low-stock/seat alerts, and {overdue_invoices_count} overdue invoices."
        ),
        "what_changed": [
            f"{new_leads_count} enquiries added to Lead Master.",
            f"{orders_count} orders logged in Store Manager.",
        ],
        "at_risk": [
            f"{low_stock_count} course/product item(s) below seat threshold." if low_stock_count else "Inventory/seats healthy.",
            f"{overdue_invoices_count} invoice(s) overdue." if overdue_invoices_count else "All invoices up to date.",
        ],
        "next_actions": [
            "Review and approve pending Sentinel drafts and payment reminders.",
            "Follow up top-scored qualified leads before seats fill.",
            "Restock or open a new batch for low-seat courses.",
        ],
    }
