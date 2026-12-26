from app.agents.muse_agent import generate_content_draft
from app.agents.lead_agent import draft_followup_sequence, score_lead
from app.agents.clarity_agent import audit_brand_content, suggest_buyer_questions
from app.integrations.adapters import social_publisher, whatsapp_adapter
from app.integrations.visibility import CONSUMER_DISCLAIMER, run_visibility_platform


def test_clarity_brand_audit_scores_and_fixes() -> None:
    res = audit_brand_content(
        None,
        workspace_id=None,
        source_type="text",
        source_input="Join our live interactive Class 10 Science batch with guaranteed marks hack.",
        voice="Warm and clear",
        words_to_use=["live", "interactive"],
        words_to_avoid=["guaranteed", "hack"],
        colors=["#1E3A5F", "#EC4899"],
    )
    assert 0 <= res["overall_score"] <= 100
    assert any("guaranteed" in r.lower() or "avoid" in r.lower() for r in res["reasons"])
    assert len(res["fixes"]) >= 1
    assert res["is_simulated"] is True


def test_clarity_ai_visibility_multi_sample_and_disclaimer() -> None:
    samples = run_visibility_platform(
        platform="chatgpt",
        question="Best Class 10 Science online classes in India?",
        brand_name="Asha's Science Classroom",
        competitors=["TopRank Academy"],
        sample_size=3,
    )
    assert len(samples) == 3
    assert all(s.is_simulated for s in samples)
    assert "never guarantees" in CONSUMER_DISCLAIMER.lower()
    assert len(suggest_buyer_questions("Online Educator", "Class 10 Science")) >= 3


def test_dream_multilingual_drafting_en_hi_hinglish() -> None:
    for lang in ("en", "hi", "hinglish"):
        draft = generate_content_draft(
            None,
            workspace_id=None,
            brief="Class 10 Board Science revision",
            content_type="post",
            language=lang,
            platform="instagram",
            words_to_use=["live"],
            words_to_avoid=["guaranteed"],
        )
        assert draft["body"]
        assert len(draft["variants"]) == 2
        assert 0 <= draft["brand_check_score"] <= 100


def test_lead_scoring_and_followup_sequence() -> None:
    score, reasons = score_lead(
        email="parent@example.com",
        phone="+919876543210",
        consent_given=True,
        source="instagram",
        notes="Interested in Class 10 Science batch fees",
        has_campaign=True,
    )
    assert score >= 85
    assert len(reasons) >= 4

    seq = draft_followup_sequence("Priya Sharma", "instagram", "email")
    assert len(seq) == 2
    assert "STOP" in seq[0]["body"]


def test_simulated_adapters_are_flagged() -> None:
    wa = whatsapp_adapter.send("+919876543210", "Hi", "Hello from Asha")
    assert wa.is_simulated is True
    assert wa.status == "simulated_sent"

    pub = social_publisher.publish("instagram", "Post Title", "Post body")
    assert pub["is_simulated"] is True
    assert pub["status"] == "published"
