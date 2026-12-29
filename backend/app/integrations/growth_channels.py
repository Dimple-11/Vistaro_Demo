"""Phase 4 Growth Channels integration adapters:
- Whisper audio memo transcription (OpenAI API; honest demo fallback)
- SEO FAQ JSON-LD builder & validator
- WordPress REST draft/publish client (with SSRF protection)
- Reddit thread discovery & deterministic intent/relevance/recency/engagement ranking
- YouTube Data API v3 read-only video stats (upload strictly off by default)
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import math
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

from app.core.config import settings
from app.services.safe_fetch import SafeFetchError, validate_public_url


class GrowthChannelError(RuntimeError):
    """Raised when an external growth-channel provider fails or is misconfigured."""


# ---------------------------------------------------------------------------
# Whisper Audio Transcription
# ---------------------------------------------------------------------------

def transcribe_audio_memo(
    *,
    filename: str,
    content_bytes: bytes,
    content_type: str = "audio/webm",
    language: str = "en",
) -> dict[str, Any]:
    """Transcribe an uploaded founder voice memo via OpenAI Whisper.

    Never claims to train a custom voice model.
    """
    if not content_bytes:
        raise GrowthChannelError("Uploaded audio file is empty.")
    if len(content_bytes) > 25 * 1024 * 1024:
        raise GrowthChannelError("Audio memo exceeds the 25 MB Whisper limit.")

    if not settings.OPENAI_API_KEY:
        if not settings.DEMO_MODE:
            raise GrowthChannelError("OPENAI_API_KEY is required for live Whisper transcription.")
        digest = hashlib.sha1(content_bytes[:4096] + filename.encode("utf-8")).hexdigest()[:6]
        return {
            "transcript": (
                f"Here is a quick founder note ({digest}). Our customers ask every week how to stay "
                "consistent with content without sacrificing brand voice or accuracy. "
                "The key is keeping a human review gate on every draft and repurposing one real insight "
                "across LinkedIn, X, and short-form video."
            ),
            "duration_seconds": round(max(12.0, min(180.0, len(content_bytes) / 16000.0)), 1),
            "provider": "demo_mock",
            "is_simulated": True,
        }

    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                files={"file": (filename or "memo.webm", content_bytes, content_type)},
                data={
                    "model": "whisper-1",
                    "response_format": "verbose_json",
                    "language": "en" if language == "hinglish" else language,
                },
            )
            if resp.status_code >= 400:
                raise GrowthChannelError(f"Whisper API error {resp.status_code}: {resp.text[:250]}")
            data = resp.json()
            return {
                "transcript": (data.get("text") or "").strip(),
                "duration_seconds": float(data.get("duration") or 0.0) or None,
                "provider": "openai_whisper",
                "is_simulated": False,
            }
    except GrowthChannelError:
        raise
    except Exception as exc:
        raise GrowthChannelError(f"Whisper transcription failed: {exc}") from exc


# ---------------------------------------------------------------------------
# SEO Engine helpers
# ---------------------------------------------------------------------------

def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:120] or "seo-article"


def build_faq_json_ld(faq_items: list[dict[str, str]]) -> dict[str, Any]:
    entities: list[dict[str, Any]] = []
    for item in faq_items:
        q = (item.get("question") or "").strip()
        a = (item.get("answer") or "").strip()
        if not q or not a:
            continue
        entities.append(
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": a,
                },
            }
        )
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": entities,
    }


def validate_faq_json_ld(schema: dict[str, Any]) -> bool:
    if schema.get("@context") != "https://schema.org":
        return False
    if schema.get("@type") != "FAQPage":
        return False
    entities = schema.get("mainEntity")
    if not isinstance(entities, list) or not entities:
        return False
    for ent in entities:
        if not isinstance(ent, dict) or ent.get("@type") != "Question" or not ent.get("name"):
            return False
        ans = ent.get("acceptedAnswer")
        if not isinstance(ans, dict) or ans.get("@type") != "Answer" or not ans.get("text"):
            return False
    return True


# ---------------------------------------------------------------------------
# WordPress REST adapter (requires Sentinel approval before execution)
# ---------------------------------------------------------------------------

def publish_to_wordpress(
    *,
    site_url: str,
    username: str,
    app_password: str,
    title: str,
    slug: str,
    content_markdown: str,
    meta_description: str = "",
    wp_status: str = "draft",
) -> dict[str, Any]:
    base = site_url.rstrip("/")
    try:
        validate_public_url(base, allow_private=settings.MUSE_FETCH_ALLOW_PRIVATE_IN_TEST)
    except SafeFetchError as exc:
        raise GrowthChannelError(f"WordPress URL rejected by safety policy: {exc}") from exc

    if wp_status not in ("draft", "publish"):
        raise GrowthChannelError("WordPress status must be 'draft' or 'publish'.")

    endpoint = f"{base}/wp-json/wp/v2/posts"
    payload = {
        "title": title,
        "slug": slug,
        "content": content_markdown,
        "excerpt": meta_description,
        "status": wp_status,
    }
    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                endpoint,
                auth=(username, app_password),
                json=payload,
                headers={"Accept": "application/json"},
            )
            if resp.status_code >= 400:
                raise GrowthChannelError(f"WordPress REST API error {resp.status_code}: {resp.text[:250]}")
            data = resp.json()
            return {
                "wordpress_post_id": str(data.get("id", "")),
                "wordpress_status": data.get("status", wp_status),
                "wordpress_url": data.get("link") or f"{base}/?p={data.get('id', '')}",
                "is_simulated": False,
            }
    except GrowthChannelError:
        raise
    except Exception as exc:
        raise GrowthChannelError(f"WordPress publish failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Reddit discovery & deterministic ranking (manual reply only)
# ---------------------------------------------------------------------------

INTENT_PATTERNS = re.compile(
    r"\b(recommend|alternative|best|looking for|switch from|vs|comparison|how do you|help with|tool for)\b",
    re.IGNORECASE,
)


def score_reddit_thread(
    *,
    title: str,
    selftext: str,
    keywords: list[str],
    created_utc: float,
    ups: int,
    num_comments: int,
    now_ts: float | None = None,
) -> dict[str, float]:
    """Deterministic multi-factor score (0..100) for ranking Reddit threads."""
    now = now_ts if now_ts is not None else datetime.now(timezone.utc).timestamp()
    combined = f"{title} {selftext}".lower()

    # Intent (0..30)
    intent_hits = len(INTENT_PATTERNS.findall(combined))
    intent = min(30.0, 8.0 + intent_hits * 7.0) if intent_hits else 5.0

    # Relevance (0..35)
    clean_kw = [k.strip().lower() for k in keywords if k.strip()]
    if clean_kw:
        matched = sum(1 for k in clean_kw if k in combined)
        relevance = round((matched / len(clean_kw)) * 35.0, 1)
    else:
        relevance = 15.0

    # Recency (0..20)
    age_hours = max(0.0, (now - created_utc) / 3600.0)
    recency = max(0.0, round(20.0 * math.exp(-age_hours / 96.0), 1))

    # Engagement (0..15)
    raw_eng = max(0, ups) + max(0, num_comments) * 2
    engagement = min(15.0, round(math.log1p(raw_eng) * 3.0, 1))

    total = round(min(100.0, intent + relevance + recency + engagement), 1)
    return {
        "total": total,
        "intent": round(intent, 1),
        "relevance": round(relevance, 1),
        "recency": round(recency, 1),
        "engagement": round(engagement, 1),
    }


def search_reddit_threads(
    *,
    keywords: list[str],
    subreddits: list[str] | None = None,
    competitors: list[str] | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Search Reddit threads via OAuth app credentials; never auto-posts replies."""
    query_terms = [k.strip() for k in (keywords + (competitors or [])) if k.strip()]
    query = " OR ".join(query_terms[:6]) or "content marketing"
    clean_subs = [s.strip().lstrip("r/").strip("/") for s in (subreddits or []) if s.strip()]

    if not settings.REDDIT_CLIENT_ID or not settings.REDDIT_CLIENT_SECRET:
        if not settings.DEMO_MODE:
            raise GrowthChannelError("REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET are required for live Reddit search.")
        now = datetime.now(timezone.utc).timestamp()
        sample_sub = clean_subs[0] if clean_subs else "SaaS"
        sample_kw = query_terms[0] if query_terms else "content workflow"
        demo_threads = [
            {
                "id": "demo_r1",
                "subreddit": sample_sub,
                "title": f"Looking for a better {sample_kw} tool with human approval gates?",
                "selftext": f"We tried a few {sample_kw} platforms, what alternative do you recommend?",
                "url": f"https://www.reddit.com/r/{sample_sub}/comments/demo_r1/",
                "ups": 42,
                "num_comments": 19,
                "created_utc": now - 6 * 3600,
            },
            {
                "id": "demo_r2",
                "subreddit": sample_sub,
                "title": f"How do you keep brand voice consistent across {sample_kw} channels?",
                "selftext": "Looking for practical tips from small teams.",
                "url": f"https://www.reddit.com/r/{sample_sub}/comments/demo_r2/",
                "ups": 18,
                "num_comments": 8,
                "created_utc": now - 30 * 3600,
            },
        ]
        ranked = []
        for t in demo_threads:
            scores = score_reddit_thread(
                title=t["title"],
                selftext=t["selftext"],
                keywords=query_terms,
                created_utc=t["created_utc"],
                ups=t["ups"],
                num_comments=t["num_comments"],
                now_ts=now,
            )
            ranked.append({**t, "scores": scores, "is_simulated": True})
        ranked.sort(key=lambda x: x["scores"]["total"], reverse=True)
        return {"mode": "demo_simulated", "is_simulated": True, "threads": ranked[:limit]}

    headers = {"User-Agent": settings.REDDIT_USER_AGENT}
    with httpx.Client(timeout=15.0, headers=headers) as client:
        tok = client.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(settings.REDDIT_CLIENT_ID, settings.REDDIT_CLIENT_SECRET),
            data={"grant_type": "client_credentials"},
        )
        if tok.status_code >= 400:
            raise GrowthChannelError(f"Reddit OAuth error {tok.status_code}: {tok.text[:200]}")
        access_token = tok.json()["access_token"]
        api_headers = {**headers, "Authorization": f"Bearer {access_token}"}

        target_url = (
            f"https://oauth.reddit.com/r/{'+'.join(clean_subs[:5])}/search"
            if clean_subs
            else "https://oauth.reddit.com/search"
        )
        resp = client.get(
            target_url,
            headers=api_headers,
            params={"q": query, "sort": "relevance", "t": "month", "limit": min(25, max(5, limit)), "restrict_sr": "on" if clean_subs else "off"},
        )
        if resp.status_code >= 400:
            raise GrowthChannelError(f"Reddit search error {resp.status_code}: {resp.text[:200]}")
        children = resp.json().get("data", {}).get("children", [])
        now = datetime.now(timezone.utc).timestamp()
        ranked = []
        for child in children:
            d = child.get("data", {})
            title = d.get("title", "")
            selftext = (d.get("selftext") or "")[:600]
            scores = score_reddit_thread(
                title=title,
                selftext=selftext,
                keywords=query_terms,
                created_utc=float(d.get("created_utc") or now),
                ups=int(d.get("ups") or 0),
                num_comments=int(d.get("num_comments") or 0),
                now_ts=now,
            )
            ranked.append(
                {
                    "id": d.get("id", ""),
                    "subreddit": d.get("subreddit", ""),
                    "title": title,
                    "selftext": selftext[:350],
                    "url": f"https://www.reddit.com{d.get('permalink', '')}",
                    "ups": int(d.get("ups") or 0),
                    "num_comments": int(d.get("num_comments") or 0),
                    "created_utc": float(d.get("created_utc") or now),
                    "scores": scores,
                    "is_simulated": False,
                }
            )
        ranked.sort(key=lambda x: x["scores"]["total"], reverse=True)
        return {"mode": "live", "is_simulated": False, "threads": ranked[:limit]}


# ---------------------------------------------------------------------------
# YouTube Data API v3 (read-only by default; upload disabled)
# ---------------------------------------------------------------------------

def extract_youtube_video_id(url: str) -> str | None:
    cleaned = (url or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", cleaned):
        return cleaned
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if host in ("youtu.be",):
        vid = parsed.path.strip("/").split("/")[0]
        return vid if len(vid) == 11 else None
    if "youtube.com" in host:
        qs = parse_qs(parsed.query)
        if qs.get("v"):
            return qs["v"][0][:11]
        parts = [p for p in parsed.path.split("/") if p]
        for marker in ("shorts", "embed", "live"):
            if marker in parts:
                idx = parts.index(marker)
                if idx + 1 < len(parts):
                    return parts[idx + 1][:11]
    return None


def fetch_youtube_video_stats(video_id: str) -> dict[str, Any]:
    """Fetch public views, likes, and comments using YouTube Data API v3 (read-only)."""
    if not settings.YOUTUBE_API_KEY:
        if not settings.DEMO_MODE:
            raise GrowthChannelError("YOUTUBE_API_KEY is required for live YouTube stats tracking.")
        seed = int(hashlib.sha1(video_id.encode("utf-8")).hexdigest()[:6], 16)
        return {
            "video_id": video_id,
            "title": f"Tracked YouTube Video ({video_id})",
            "channel_title": "Demo Channel",
            "view_count": 500 + (seed % 14000),
            "like_count": 35 + (seed % 900),
            "comment_count": 4 + (seed % 120),
            "metric_source": "simulated",
            "is_simulated": True,
        }

    with httpx.Client(timeout=15.0) as client:
        resp = client.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "snippet,statistics", "id": video_id, "key": settings.YOUTUBE_API_KEY},
        )
        if resp.status_code >= 400:
            raise GrowthChannelError(f"YouTube Data API error {resp.status_code}: {resp.text[:250]}")
        items = resp.json().get("items", [])
        if not items:
            raise GrowthChannelError(f"YouTube video '{video_id}' not found or not public.")
        item = items[0]
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        return {
            "video_id": video_id,
            "title": snippet.get("title", ""),
            "channel_title": snippet.get("channelTitle", ""),
            "view_count": int(stats.get("viewCount") or 0),
            "like_count": int(stats.get("likeCount") or 0),
            "comment_count": int(stats.get("commentCount") or 0),
            "metric_source": "api",
            "is_simulated": False,
        }
