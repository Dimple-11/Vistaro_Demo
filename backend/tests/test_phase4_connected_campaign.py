from app.services.campaign_report import can_transition_task, compute_funnel_report


def test_funnel_report_detects_behind_pace_and_suggests_adjustment() -> None:
    rep = compute_funnel_report(
        content_count=4,
        approved_count=2,
        published_count=1,
        leads_count=10,
        qualified_count=5,
        booked_count=2,
        target_value=50,
        days_elapsed=15,
        deadline_days=30,
    )
    assert rep["progress"]["behind_pace"] is True
    assert rep["progress"]["percent"] == 10.0
    assert "5/50" in rep["suggested_adjustment"]
    assert rep["funnel"]["calls_booked"] == 2


def test_funnel_report_on_track() -> None:
    rep = compute_funnel_report(
        content_count=6,
        approved_count=6,
        published_count=6,
        leads_count=30,
        qualified_count=28,
        booked_count=12,
        target_value=50,
        days_elapsed=15,
        deadline_days=30,
    )
    assert rep["progress"]["behind_pace"] is False
    assert "on track" in rep["suggested_adjustment"].lower()


def test_task_transition_rules() -> None:
    assert can_transition_task("retry", "failed") is True
    assert can_transition_task("retry", "completed") is False
    assert can_transition_task("cancel", "waiting_approval") is True
    assert can_transition_task("resume", "cancelled") is True
    assert can_transition_task("resume", "completed") is False
