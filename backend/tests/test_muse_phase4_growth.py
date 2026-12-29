"""Phase 4 Muse Growth Channels unit & contract tests."""
from __future__ import annotations

from datetime import datetime, timezone

from app.integrations.growth_channels import (
    build_faq_json_ld,
    extract_youtube_video_id,
    fetch_youtube_video_stats,
    score_reddit_thread,
    search_reddit_threads,
    slugify,
    transcribe_audio_memo,
    validate_faq_json_ld,
)


def test_faq_json_ld_builder_and_validator():
    schema = build_faq_json_ld(
        [
            {"question": "What is Muse?", "answer": "Vistaro's AI content studio with human approvals."},
            {"question": "Does it auto-publish?", "answer": "No. Publishing always requires explicit approval."},
        ]
    )
    assert schema["@type"] == "FAQPage"
    assert len(schema["mainEntity"]) == 2
    assert validate_faq_json_ld(schema) is True
    assert validate_faq_json_ld({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": []}) is False


def test_slugify():
    assert slugify("Best Vistaro Alternatives (2026)!") == "best-vistaro-alternatives-2026"


def test_reddit_thread_scoring_ranks_high_intent_higher():
    now = datetime.now(timezone.utc).timestamp()
    high = score_reddit_thread(
        title="Looking for the best content workflow alternative? Recommend tools",
        selftext="Need content workflow with approvals",
        keywords=["content workflow"],
        created_utc=now - 3600,
        ups=50,
        num_comments=25,
        now_ts=now,
    )
    low = score_reddit_thread(
        title="Random weekend photo",
        selftext="Nothing to do with software",
        keywords=["content workflow"],
        created_utc=now - 86400 * 30,
        ups=1,
        num_comments=0,
        now_ts=now,
    )
    assert high["total"] > low["total"]
    assert 0 <= high["total"] <= 100


def test_reddit_demo_search_returns_ranked_threads():
    res = search_reddit_threads(keywords=["ai marketing"], subreddits=["SaaS"])
    assert res["threads"]
    assert res["threads"][0]["scores"]["total"] >= res["threads"][-1]["scores"]["total"]


def test_youtube_video_id_extraction():
    assert extract_youtube_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_youtube_video_id("https://example.com/not-youtube") is None


def test_youtube_demo_stats_are_labeled_simulated():
    stats = fetch_youtube_video_stats("dQw4w9WgXcQ")
    assert stats["video_id"] == "dQw4w9WgXcQ"
    assert stats["metric_source"] in ("api", "simulated")


def test_whisper_demo_transcription():
    tx = transcribe_audio_memo(filename="note.webm", content_bytes=b"0" * 1024, language="en")
    assert tx["transcript"]
    assert tx["provider"] in ("demo_mock", "openai_whisper")
