"""Muse Content Agent — multilingual drafting (EN, HI, Hinglish) and brand check."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.gateway.llm import llm_gateway


def generate_content_draft(
    db: Session | None,
    *,
    workspace_id: str | None,
    brief: str,
    content_type: str,
    language: str,
    platform: str,
    voice: str = "",
    words_to_use: list[str] | None = None,
    words_to_avoid: list[str] | None = None,
) -> dict[str, Any]:
    use_words = words_to_use or []
    avoid_words = words_to_avoid or []

    llm_resp = llm_gateway.generate(
        db=db,
        workspace_id=workspace_id,
        prompt=f"Create a {content_type} in {language} for {platform}. Brief: {brief}. Voice: {voice}",
        system_prompt="You are Vistaro's Muse Content Agent.",
        task="content_draft",
    )

    if language == "hi":
        body = (
            f"क्या आप {brief} के लिए एक आसान और भरोसेमंद तरीका ढूंढ रहे हैं? "
            f"हमारी लाइव इंटरैक्टिव कक्षाओं में सरल भाषा, त्वरित प्रश्नोत्तरी और डाउट-सॉल्विंग से तैयारी करें। "
            f"आज ही अपनी सीट बुक करें!"
        )
        variant_b = f"{brief} — अब रटना नहीं, समझकर सीखना! आज ही फ्री डेमो क्लास जॉइन करें।"
    elif language == "hinglish":
        body = (
            f"{brief} ke liye confused ho? Ab tension mat lo! "
            f"Live interactive classes, easy concepts aur instant doubt solving ke saath apni preparation strong banao. "
            f"Aaj hi free demo slot book karo!"
        )
        variant_b = f"Exam prep ya skill growth — {brief} ka smart tareeka yahan hai. Click karke seat reserve karo!"
    else:
        body = (
            f"Looking for a clearer way to master {brief}? "
            f"Join our live, practical sessions with guided examples, quick quizzes, and instant doubt support. "
            f"Book your spot today!"
        )
        variant_b = f"Stop guessing about {brief}. Learn step by step with real examples and reserve a free demo call."

    # Simple Clarity brand check
    lower_body = body.lower()
    score = 82
    for w in use_words:
        if w.lower() in lower_body:
            score += 4
    for w in avoid_words:
        if w.lower() in lower_body:
            score -= 10
    score = max(0, min(100, score))

    return {
        "body": body,
        "variants": [
            {"label": "Variant A (Direct)", "body": body},
            {"label": "Variant B (Hook)", "body": variant_b},
        ],
        "brand_check_score": score,
        "llm_note": llm_resp.content,
        "is_simulated": llm_resp.is_simulated,
    }
