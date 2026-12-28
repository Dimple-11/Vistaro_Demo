"""Versioned Video Render Engine adapter (mock + live), fal.ai Wan/Kling clip adapter,
HMAC-SHA256 webhook verification, and Attention Wizard / Clone-a-Reel script generation.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any
from uuid import uuid4

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.gateway.llm import llm_gateway, wrap_untrusted_data
from app.services.brand_validator import validate_against_voice

FAL_VIDEO_MODELS: dict[str, dict[str, Any]] = {
    "wan": {"label": "fal.ai Wan 2.1", "endpoint": "fal-ai/wan/v2.1/text-to-video", "points_5s": 30, "points_10s": 55},
    "kling": {"label": "fal.ai Kling 1.6", "endpoint": "fal-ai/kling-video/v1.6/standard/text-to-video", "points_5s": 30, "points_10s": 55},
}


# ---------------------------------------------------------------------------
# HMAC-SHA256 Webhook Signing & Verification
# ---------------------------------------------------------------------------

def sign_webhook_payload(secret: str, timestamp: str, raw_body: bytes) -> str:
    msg = f"{timestamp}.".encode("utf-8") + raw_body
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook_signature(
    *,
    secret: str,
    timestamp: str | None,
    signature: str | None,
    raw_body: bytes,
    max_skew_seconds: int = 300,
) -> bool:
    if not secret or not timestamp or not signature:
        return False
    try:
        ts_val = int(timestamp)
    except ValueError:
        return False
    if abs(int(time.time()) - ts_val) > max_skew_seconds:
        return False
    expected = sign_webhook_payload(secret, timestamp, raw_body)
    return hmac.compare_digest(expected, signature.strip())


# ---------------------------------------------------------------------------
# Script & Beat Plan Generation (Attention Wizard & Clone a Reel)
# ---------------------------------------------------------------------------

def _build_word_timings(beats: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], float]:
    timings: list[dict[str, Any]] = []
    cursor_ms = 0
    for beat in beats:
        words = str(beat.get("narration", "")).split()
        for w in words:
            dur = max(180, min(650, len(w) * 55))
            timings.append({"word": w, "start_ms": cursor_ms, "end_ms": cursor_ms + dur})
            cursor_ms += dur + 40
        cursor_ms += 250
    return timings, round(cursor_ms / 1000.0, 2)


def generate_reel_script(
    db: Session,
    *,
    workspace_id: str,
    topic: str,
    format_type: str = "short",
    language: str = "en",
    voice: str = "",
    words_to_avoid: list[str] | None = None,
    blueprint_beats: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate structured beat plan, caption, and hashtags.

    When `blueprint_beats` is provided (Clone a Reel), ONLY the beat structure/roles/timing
    are reused — narration is written completely fresh in the brand voice.
    """
    if blueprint_beats:
        roles = [str(b.get("role") or f"Beat {i+1}") for i, b in enumerate(blueprint_beats[:8])]
    elif format_type == "long":
        roles = ["Hook", "Problem", "Framework Step 1", "Framework Step 2", "Proof/Example", "CTA"]
    else:
        roles = ["Hook", "Problem", "Insight", "CTA"]

    safe_topic = wrap_untrusted_data(topic[:1000], source="reel_topic")
    prompt = (
        f"Write a {format_type} video reel script in '{language}' with roles: {roles}. "
        f"Brand voice: {voice or 'Clear, practical'}. Forbidden words: {words_to_avoid or []}.\n"
        f"Topic:\n{safe_topic}"
    )
    resp = llm_gateway.generate(
        db=db,
        workspace_id=workspace_id,
        prompt=prompt,
        system_prompt="You are Vistaro Muse's Attention Wizard scriptwriter. Reuse beat structure only, never source footage or scripts.",
        task="video_script",
        feature="attention_wizard_script",
    )

    beats: list[dict[str, Any]] = []
    if resp.is_simulated:
        for idx, role in enumerate(roles):
            if role.lower() == "hook":
                narration = f"Stop overlooking this simple truth about {topic[:80]}."
                keywords = ["close up", "dynamic intro"]
            elif "cta" in role.lower():
                narration = f"Save this reel and follow for the next practical breakdown on {topic[:50]}."
                keywords = ["notebook", "minimal workspace"]
            else:
                narration = f"Step {idx}: Focus on one clear takeaway for {topic[:70]} and test it today."
                keywords = ["whiteboard", "creator desk", "focus study"]
            beats.append(
                {
                    "index": idx,
                    "role": role,
                    "narration": narration,
                    "broll_keywords": keywords,
                    "duration_ms": 4000,
                }
            )
    else:
        # Split live LLM lines into beats mapped onto the requested roles
        lines = [ln.strip() for ln in resp.content.splitlines() if ln.strip()]
        for idx, role in enumerate(roles):
            narration = lines[idx] if idx < len(lines) else f"Key insight for {role}: {topic[:60]}."
            beats.append(
                {
                    "index": idx,
                    "role": role,
                    "narration": narration[:280],
                    "broll_keywords": ["b-roll", topic.split()[0][:20] if topic.split() else "minimal"],
                    "duration_ms": 4000,
                }
            )

    full_text = " ".join(b["narration"] for b in beats)
    check = validate_against_voice(full_text, forbidden_phrases=words_to_avoid)
    tag_seed = (topic.split()[0] if topic.split() else "vistaro").lower()
    clean_tag = "".join(ch for ch in tag_seed if ch.isalnum()) or "vistaro"
    return {
        "beats": beats,
        "caption": f"{beats[0]['narration']} Full breakdown inside.",
        "hashtags": [f"#{clean_tag}", "#contentstrategy", "#vistaromuse"],
        "forbidden_violations": check.violations,
        "is_simulated": resp.is_simulated,
    }


# ---------------------------------------------------------------------------
# GPU Video Render Engine Client (v1 Contract: mock + live)
# ---------------------------------------------------------------------------

def get_engine_health() -> dict[str, Any]:
    mode = (settings.MUSE_VIDEO_ENGINE_MODE or "mock").lower()
    if mode != "live" or not settings.MUSE_VIDEO_ENGINE_URL:
        return {
            "status": "ok",
            "mode": "mock",
            "version": "1.0.0-mock",
            "capabilities": ["tts_chatterbox_mock", "remotion_render_mock", "word_timings_mock"],
            "queue_depth": 0,
            "note": "Running built-in deterministic mock engine. Set MUSE_VIDEO_ENGINE_MODE=live and MUSE_VIDEO_ENGINE_URL for GPU renders.",
        }
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(
                f"{settings.MUSE_VIDEO_ENGINE_URL.rstrip('/')}/v1/health",
                headers={"Authorization": f"Bearer {settings.MUSE_VIDEO_ENGINE_API_KEY}"},
            )
            resp.raise_for_status()
            data = resp.json()
            data["mode"] = "live"
            return data
    except Exception as exc:
        return {"status": "degraded", "mode": "live", "error": str(exc)[:200]}


def generate_engine_audio(
    *,
    project_id: str,
    beats: list[dict[str, Any]],
    language: str,
    idempotency_key: str,
    simulate_failure: bool = False,
) -> dict[str, Any]:
    if simulate_failure and settings.DEMO_MODE:
        raise RuntimeError("Simulated TTS engine failure")

    mode = (settings.MUSE_VIDEO_ENGINE_MODE or "mock").lower()
    if mode != "live" or not settings.MUSE_VIDEO_ENGINE_URL:
        timings, duration = _build_word_timings(beats)
        job_id = f"mock-audio-{hashlib.sha1(idempotency_key.encode()).hexdigest()[:10]}"
        return {
            "job_id": job_id,
            "status": "completed",
            "audio_url": f"https://example.invalid/mock-audio/{project_id}/{job_id}.mp3",
            "duration_seconds": duration,
            "word_timings": timings,
            "engine_mode": "mock",
            "is_simulated": True,
        }

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            f"{settings.MUSE_VIDEO_ENGINE_URL.rstrip('/')}/v1/jobs/audio",
            headers={
                "Authorization": f"Bearer {settings.MUSE_VIDEO_ENGINE_API_KEY}",
                "X-Idempotency-Key": idempotency_key,
            },
            json={"project_id": project_id, "language": language, "beats": beats, "idempotency_key": idempotency_key},
        )
        resp.raise_for_status()
        data = resp.json()
        data["engine_mode"] = "live"
        data["is_simulated"] = False
        return data


def render_engine_reel(
    *,
    project_id: str,
    format_type: str,
    audio_url: str,
    word_timings: list[dict[str, Any]],
    beats: list[dict[str, Any]],
    idempotency_key: str,
    simulate_failure: bool = False,
) -> dict[str, Any]:
    if simulate_failure and settings.DEMO_MODE:
        raise RuntimeError("Simulated render worker GPU timeout")

    mode = (settings.MUSE_VIDEO_ENGINE_MODE or "mock").lower()
    if mode != "live" or not settings.MUSE_VIDEO_ENGINE_URL:
        job_id = f"mock-reel-{hashlib.sha1(idempotency_key.encode()).hexdigest()[:10]}"
        return {
            "job_id": job_id,
            "status": "completed",
            "render_url": f"https://example.invalid/mock-reels/{project_id}/{job_id}.mp4",
            "engine_mode": "mock",
            "is_simulated": True,
        }

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            f"{settings.MUSE_VIDEO_ENGINE_URL.rstrip('/')}/v1/jobs/render",
            headers={
                "Authorization": f"Bearer {settings.MUSE_VIDEO_ENGINE_API_KEY}",
                "X-Idempotency-Key": idempotency_key,
            },
            json={
                "project_id": project_id,
                "format": format_type,
                "audio_url": audio_url,
                "word_timings": word_timings,
                "scenes": beats,
                "idempotency_key": idempotency_key,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        data["engine_mode"] = "live"
        data["is_simulated"] = False
        return data


# ---------------------------------------------------------------------------
# fal.ai AI Video Clips (Wan / Kling) — Async with webhook + polling fallback
# ---------------------------------------------------------------------------

def submit_fal_video_clip(
    *,
    prompt: str,
    model_key: str,
    duration_seconds: int = 5,
    simulate_failure: bool = False,
) -> dict[str, Any]:
    if model_key not in FAL_VIDEO_MODELS:
        raise ValueError(f"Unsupported model '{model_key}'. Choose: {', '.join(FAL_VIDEO_MODELS)}")
    spec = FAL_VIDEO_MODELS[model_key]
    if simulate_failure and settings.DEMO_MODE:
        raise RuntimeError("Simulated fal.ai clip generation failure")

    if settings.DEMO_MODE or not settings.FAL_API_KEY:
        if not settings.DEMO_MODE and not settings.FAL_API_KEY:
            raise RuntimeError("FAL_API_KEY is not configured.")
        job_id = f"mock-fal-{uuid4().hex[:10]}"
        return {
            "provider_job_id": job_id,
            "model_endpoint": spec["endpoint"],
            "status": "completed",
            "video_url": f"https://example.invalid/mock-clips/{job_id}.mp4",
            "is_simulated": True,
        }

    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            f"https://queue.fal.run/{spec['endpoint']}",
            headers={"Authorization": f"Key {settings.FAL_API_KEY}", "Content-Type": "application/json"},
            json={"prompt": prompt, "duration": duration_seconds},
        )
        resp.raise_for_status()
        data = resp.json()
        return {
            "provider_job_id": data.get("request_id", ""),
            "model_endpoint": spec["endpoint"],
            "status": "queued",
            "video_url": None,
            "is_simulated": False,
        }


def poll_fal_video_clip(*, model_endpoint: str, provider_job_id: str) -> dict[str, Any]:
    if provider_job_id.startswith("mock-fal-"):
        return {
            "status": "completed",
            "video_url": f"https://example.invalid/mock-clips/{provider_job_id}.mp4",
            "is_simulated": True,
        }
    if not settings.FAL_API_KEY:
        raise RuntimeError("FAL_API_KEY is not configured.")
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(
            f"https://queue.fal.run/{model_endpoint}/requests/{provider_job_id}",
            headers={"Authorization": f"Key {settings.FAL_API_KEY}"},
        )
        if resp.status_code == 202:
            return {"status": "processing", "video_url": None}
        resp.raise_for_status()
        data = resp.json()
        video = (data.get("video") or {}).get("url")
        return {"status": "completed" if video else "processing", "video_url": video}
