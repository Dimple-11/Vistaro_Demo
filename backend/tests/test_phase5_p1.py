from app.agents.p1_agents import (
    answer_support_question,
    build_weekly_summary,
    evaluate_experiment,
    forecast_performance,
)


def test_support_agent_protects_order_details_until_verified() -> None:
    unverified = answer_support_question(
        question="What is my order status?",
        faqs=[],
        verified_orders=[{"order_number": "ORD-123", "status": "confirmed", "total_inr": 2999}],
        is_verified_buyer=False,
    )
    assert "verify" in unverified["answer"].lower()
    assert "ORD-123" not in unverified["answer"]
    assert "AI assistant" in unverified["answer"]

    verified = answer_support_question(
        question="What is my order status?",
        faqs=[],
        verified_orders=[{"order_number": "ORD-123", "status": "confirmed", "total_inr": 2999}],
        is_verified_buyer=True,
    )
    assert "ORD-123" in verified["answer"]


def test_support_agent_answers_faq_and_hands_off_unknown() -> None:
    faq_res = answer_support_question(
        question="Do you offer refunds for the batch?",
        faqs=[{"question": "What is the refund policy?", "answer": "Full refund within 7 days."}],
        verified_orders=[],
        is_verified_buyer=False,
    )
    assert faq_res["status"] == "answered_auto"
    assert "7 days" in faq_res["answer"]

    unknown = answer_support_question(
        question="Can my cousin join from Singapore at midnight?",
        faqs=[{"question": "What is the refund policy?", "answer": "Full refund within 7 days."}],
        verified_orders=[],
        is_verified_buyer=False,
    )
    assert unknown["status"] == "handed_off"
    assert unknown["needs_owner_approval"] is True


def test_forecast_and_experiment_evaluation() -> None:
    low = forecast_performance([100, 200], [1, 2])
    assert low["confidence"] == "not_enough_data"

    ok = forecast_performance([1000, 1200, 1100, 900], [10, 12, 11, 9])
    assert ok["reach_low"] < ok["reach_high"]

    inc = evaluate_experiment([
        {"label": "Variant A", "impressions": 40, "conversions": 5},
        {"label": "Variant B", "impressions": 40, "conversions": 1},
    ])
    assert inc["status"] == "inconclusive"

    win = evaluate_experiment([
        {"label": "Variant A", "impressions": 200, "conversions": 10},
        {"label": "Variant B", "impressions": 200, "conversions": 22},
    ])
    assert win["status"] == "completed"
    assert win["winner_label"] == "Variant B"


def test_weekly_summary_includes_risks_and_actions() -> None:
    s = build_weekly_summary(low_stock_count=1, overdue_invoices_count=2, new_leads_count=12, orders_count=4)
    assert "12 new leads" in s["summary_text"]
    assert len(s["next_actions"]) == 3
