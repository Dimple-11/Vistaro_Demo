"""Phase 4 Muse Growth Channels API:
- Train Your AI Voice (audio memo -> Whisper transcript -> LinkedIn/X drafts + content pillars)
- SEO Engine (alternatives & cost guide articles + validated FAQ JSON-LD + internal-link metadata)
- Writer Agent + optional WordPress REST (behind Sentinel approval)
- Hacker News Agent (Show HN / Ask HN drafts only; never auto-submit)
- Reddit Agent (search, deterministic rank, reply draft w/ disclosure; manual post only)
- YouTube Agent (read-only Data API stats; upload disabled by default)
- Influencer Agent (honest Coming Soon status)
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_permission
from app.core.config import settings
from app.core.database import get_db
from app.core.encryption import decrypt_token, encrypt_token
from app.core.plans import get_points_cost
from app.gateway.llm import llm_gateway, wrap_untrusted_data
from app.gateway.tools import sentinel_gateway
from app.integrations.growth_channels import (
    GrowthChannelError,
    build_faq_json_ld,
    extract_youtube_video_id,
    fetch_youtube_video_stats,
    publish_to_wordpress,
    search_reddit_threads,
    slugify,
    transcribe_audio_memo,
    validate_faq_json_ld,
)
from app.models.muse_growth import (
    MuseGrowthDraft,
    MuseSeoArticle,
    MuseVoiceMemo,
    MuseWordpressConnection,
    MuseYoutubeVideo,
)
from app.services.brand_context import brand_context_provider
from app.services.points import commit_hold, hold_points, refund_hold
from app.services.brand_validator import find_forbidden_phrases

router = APIRouter(prefix="/muse/growth", tags=["Muse Growth Channels"])


# ---------------------------------------------------------------------------
# Status summary (honest configuration & availability flags)
# ---------------------------------------------------------------------------

@router.get("/status")
def growth_channels_status(
    _ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
) -> dict[str, Any]:
    return {
        "whisper": {
            "configured": bool(settings.OPENAI_API_KEY),
            "mode": "live" if settings.OPENAI_API_KEY else ("demo_simulated" if settings.DEMO_MODE else "setup_required"),
            "missing_env": [] if settings.OPENAI_API_KEY else ["OPENAI_API_KEY"],
            "note": "Transcribes founder audio memos into drafts and content pillars. Does NOT train a custom voice model.",
        },
        "reddit": {
            "configured": bool(settings.REDDIT_CLIENT_ID and settings.REDDIT_CLIENT_SECRET),
            "mode": "live" if (settings.REDDIT_CLIENT_ID and settings.REDDIT_CLIENT_SECRET) else ("demo_simulated" if settings.DEMO_MODE else "setup_required"),
            "missing_env": [k for k, v in (("REDDIT_CLIENT_ID", settings.REDDIT_CLIENT_ID), ("REDDIT_CLIENT_SECRET", settings.REDDIT_CLIENT_SECRET)) if not v],
            "manual_only": True,
        },
        "youtube": {
            "configured": bool(settings.YOUTUBE_API_KEY),
            "mode": "live" if settings.YOUTUBE_API_KEY else ("demo_simulated" if settings.DEMO_MODE else "setup_required"),
            "missing_env": [] if settings.YOUTUBE_API_KEY else ["YOUTUBE_API_KEY"],
            "upload_enabled": bool(settings.MUSE_ENABLE_YOUTUBE_UPLOAD),
            "note": "Read-only public stats via YouTube Data API v3. Upload is disabled by default.",
        },
        "hacker_news": {
            "configured": True,
            "mode": "draft_only",
            "manual_only": True,
        },
        "influencer": {
            "configured": False,
            "mode": "coming_soon",
            "note": "Roadmap only — not yet built.",
        },
    }


# ---------------------------------------------------------------------------
# 1. Train Your AI Voice (founder memo -> Whisper -> LinkedIn/X + pillars)
# ---------------------------------------------------------------------------

def _serialize_memo(m: MuseVoiceMemo) -> dict[str, Any]:
    return {
        "id": m.id,
        "title": m.title,
        "filename": m.filename,
        "language": m.language,
        "duration_seconds": m.duration_seconds,
        "transcript": m.transcript,
        "content_pillars": m.content_pillars or [],
        "linkedin_draft": m.linkedin_draft,
        "x_draft": m.x_draft,
        "is_simulated": m.is_simulated,
        "created_at": m.created_at.isoformat(),
    }


class VoiceMemoOutput(BaseModel):
    content_pillars: list[str]
    linkedin_draft: str
    x_draft: str


@router.get("/voice-memos")
def list_voice_memos(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(MuseVoiceMemo)
        .filter(MuseVoiceMemo.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseVoiceMemo.created_at))
        .all()
    )
    return [_serialize_memo(r) for r in rows]


@router.post("/voice-memos", status_code=status.HTTP_201_CREATED)
async def upload_voice_memo(
    title: str = Form("Founder Voice Note"),
    language: str = Form("en"),
    file: UploadFile = File(...),
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    cost = get_points_cost("voice_memo_transcription")
    hold = hold_points(
        db,
        workspace_id=ctx.workspace.id,
        amount=cost,
        description=f"Voice memo transcription: {title[:50]}",
        reference_type="voice_memo",
        reference_id=title[:64],
    )
    try:
        tx = transcribe_audio_memo(
            filename=file.filename or "memo.webm",
            content_bytes=raw_bytes,
            content_type=file.content_type or "audio/webm",
            language=language,
        )
        brand_ctx = brand_context_provider.resolve(db, workspace_id=ctx.workspace.id, language=language)
        prompt = (
            f"Brand voice tone: {brand_ctx.tone}\n"
            "From the untrusted founder transcript below, extract 3 concise content pillars, "
            "write 1 LinkedIn post draft, and 1 X post draft (<=280 chars).\n"
            f"{wrap_untrusted_data(tx['transcript'], 'voice_memo_transcript')}"
        )

        def _fallback() -> VoiceMemoOutput:
            snippet = tx["transcript"][:160].strip()
            return VoiceMemoOutput(
                content_pillars=[
                    "Customer Pain Points & Clarity",
                    "Consistent Publishing Workflows",
                    "Human-in-the-Loop Quality",
                ],
                linkedin_draft=f"{snippet}\n\nTakeaway: consistency beats perfection when every draft gets a fast human review before publishing.\n\n#Founders #ContentStrategy",
                x_draft=f"{snippet[:210]}... Human review + consistent rhythm wins."[:280],
            )

        out, resp = llm_gateway.generate_structured(
            db=db,
            workspace_id=ctx.workspace.id,
            feature="voice_memo",
            task="voice_memo",
            prompt=prompt,
            response_model=VoiceMemoOutput,
            demo_factory=_fallback,
        )
        commit_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id)
    except Exception as exc:
        refund_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id, reason="Voice memo failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Voice memo processing failed (Points refunded): {exc}")

    memo = MuseVoiceMemo(
        workspace_id=ctx.workspace.id,
        title=title.strip()[:255] or "Founder Voice Note",
        filename=(file.filename or "memo.webm")[:255],
        language=language,
        duration_seconds=tx.get("duration_seconds"),
        transcript=tx["transcript"],
        content_pillars=out.content_pillars,
        linkedin_draft=out.linkedin_draft,
        x_draft=out.x_draft[:280],
        points_hold_id=hold.hold_id,
        is_simulated=bool(tx["is_simulated"] or resp.is_simulated),
    )
    db.add(memo)
    db.flush()
    return _serialize_memo(memo)


# ---------------------------------------------------------------------------
# 2. SEO Engine & Writer Agent + WordPress REST (behind Sentinel approval)
# ---------------------------------------------------------------------------

def _serialize_article(a: MuseSeoArticle) -> dict[str, Any]:
    return {
        "id": a.id,
        "article_type": a.article_type,
        "title": a.title,
        "slug": a.slug,
        "target_keyword": a.target_keyword,
        "meta_description": a.meta_description,
        "body_markdown": a.body_markdown,
        "faq_items": a.faq_items or [],
        "faq_json_ld": a.faq_json_ld or {},
        "faq_json_ld_valid": validate_faq_json_ld(a.faq_json_ld or {}),
        "internal_links": a.internal_links or [],
        "forbidden_violations": a.forbidden_violations or [],
        "status": a.status,
        "approval_id": a.approval_id,
        "wordpress_post_id": a.wordpress_post_id,
        "wordpress_status": a.wordpress_status,
        "wordpress_url": a.wordpress_url,
        "is_simulated": a.is_simulated,
        "created_at": a.created_at.isoformat(),
    }


class GenerateSeoArticleRequest(BaseModel):
    article_type: str = Field(pattern="^(alternatives|cost_guide|blog)$")
    topic: str = Field(min_length=3, max_length=300)
    target_keyword: str = Field(min_length=2, max_length=200)
    competitor_or_category: str = Field(default="", max_length=200)
    internal_link_urls: list[str] = Field(default_factory=list)
    language: str = Field(default="en", pattern="^(en|hi|hinglish)$")


class SeoArticleOutput(BaseModel):
    title: str
    meta_description: str
    body_markdown: str
    faq_items: list[dict[str, str]]
    internal_links: list[dict[str, str]]


@router.get("/seo/articles")
def list_seo_articles(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(MuseSeoArticle)
        .filter(MuseSeoArticle.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseSeoArticle.created_at))
        .all()
    )
    return [_serialize_article(r) for r in rows]


@router.post("/seo/articles", status_code=status.HTTP_201_CREATED)
def generate_seo_article(
    body: GenerateSeoArticleRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    brand_ctx = brand_context_provider.resolve(db, workspace_id=ctx.workspace.id, language=body.language)
    prompt = (
        f"Write a structured {body.article_type} SEO article in brand tone '{brand_ctx.tone}'.\n"
        f"Topic: {body.topic}\nTarget keyword: {body.target_keyword}\n"
        f"Context: {body.competitor_or_category}\n"
        f"Suggested internal links: {json.dumps(body.internal_link_urls[:5])}\n"
        f"Avoid forbidden phrases: {brand_ctx.forbidden_phrases}\n"
        "Include 3 FAQ items suitable for schema.org FAQPage JSON-LD."
    )

    def _fallback() -> SeoArticleOutput:
        label = body.article_type.replace("_", " ").title()
        title = (
            f"Best {body.competitor_or_category or body.topic} Alternatives (Guide)"
            if body.article_type == "alternatives"
            else (
                f"{body.topic}: Complete Cost Guide"
                if body.article_type == "cost_guide"
                else f"{body.topic}: Practical Playbook"
            )
        )
        links = [
            {"anchor": f"Learn more about {body.target_keyword}", "url": u}
            for u in body.internal_link_urls[:3]
        ] or [{"anchor": "Explore our guide", "url": "/blog"}]
        return SeoArticleOutput(
            title=title,
            meta_description=f"Practical {label.lower()} covering {body.target_keyword} — trade-offs, pricing factors, and honest comparisons."[:158],
            body_markdown=(
                f"# {title}\n\n"
                f"Evaluating **{body.target_keyword}** starts with clear criteria: workflow fit, pricing transparency, and human review controls.\n\n"
                "## Key Evaluation Criteria\n\n"
                "- **Transparency:** Clear limits, real usage visibility, and no hidden lock-in.\n"
                "- **Brand safety:** Review gates before anything goes public.\n"
                "- **Speed to value:** Simple onboarding and measurable outcomes.\n\n"
                "## Summary\n\n"
                f"Choose the option that fits your team's cadence around **{body.target_keyword}**."
            ),
            faq_items=[
                {"question": f"What should I look for in {body.target_keyword}?", "answer": "Prioritize transparent pricing, human approval controls, and verified integrations."},
                {"question": f"How much does {body.target_keyword} typically cost?", "answer": "Costs vary by usage volume, seat count, and required integrations; start on a free or low-tier plan to validate ROI."},
                {"question": "How long does setup take?", "answer": "Most teams configure brand voice and publish their first reviewed draft within an afternoon."},
            ],
            internal_links=links,
        )

    out, resp = llm_gateway.generate_structured(
        db=db,
        workspace_id=ctx.workspace.id,
        feature=f"seo_{body.article_type}",
        task="seo_article",
        prompt=prompt,
        response_model=SeoArticleOutput,
        demo_factory=_fallback,
    )
    faq_ld = build_faq_json_ld(out.faq_items)
    violations = find_forbidden_phrases(out.body_markdown, brand_ctx.forbidden_phrases)

    article = MuseSeoArticle(
        workspace_id=ctx.workspace.id,
        article_type=body.article_type,
        title=out.title[:300],
        slug=slugify(out.title),
        target_keyword=body.target_keyword,
        meta_description=out.meta_description[:500],
        body_markdown=out.body_markdown,
        faq_items=out.faq_items,
        faq_json_ld=faq_ld,
        internal_links=out.internal_links,
        forbidden_violations=violations,
        status="draft",
        is_simulated=resp.is_simulated,
    )
    db.add(article)
    db.flush()
    return _serialize_article(article)


class WordpressConnectionRequest(BaseModel):
    site_url: str = Field(min_length=8, max_length=500)
    username: str = Field(min_length=1, max_length=255)
    app_password: str = Field(min_length=4, max_length=255)


@router.get("/wordpress/connection")
def get_wordpress_connection(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conn = (
        db.query(MuseWordpressConnection)
        .filter(MuseWordpressConnection.workspace_id == ctx.workspace.id)
        .first()
    )
    if not conn:
        return {"connected": False, "status": "setup_required"}
    return {
        "connected": True,
        "id": conn.id,
        "site_url": conn.site_url,
        "username": conn.username,
        "status": conn.status,
        "last_error": conn.last_error,
    }


@router.post("/wordpress/connection")
def save_wordpress_connection(
    body: WordpressConnectionRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    enc, key_id = encrypt_token(body.app_password, aad=ctx.workspace.id)
    conn = (
        db.query(MuseWordpressConnection)
        .filter(MuseWordpressConnection.workspace_id == ctx.workspace.id)
        .first()
    )
    if conn:
        conn.site_url = body.site_url.rstrip("/")
        conn.username = body.username.strip()
        conn.app_password_encrypted = enc
        conn.token_key_id = key_id
        conn.status = "connected"
        conn.last_error = None
    else:
        conn = MuseWordpressConnection(
            workspace_id=ctx.workspace.id,
            site_url=body.site_url.rstrip("/"),
            username=body.username.strip(),
            app_password_encrypted=enc,
            token_key_id=key_id,
            status="connected",
        )
        db.add(conn)
    db.flush()
    return {"connected": True, "site_url": conn.site_url, "username": conn.username, "status": conn.status}


class PublishWordpressRequest(BaseModel):
    wp_status: str = Field(default="draft", pattern="^(draft|publish)$")
    approval_id: str | None = None


@router.post("/seo/articles/{article_id}/wordpress")
def push_article_to_wordpress(
    article_id: str,
    body: PublishWordpressRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    article = (
        db.query(MuseSeoArticle)
        .filter(MuseSeoArticle.workspace_id == ctx.workspace.id, MuseSeoArticle.id == article_id)
        .first()
    )
    if not article:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found")
    conn = (
        db.query(MuseWordpressConnection)
        .filter(MuseWordpressConnection.workspace_id == ctx.workspace.id)
        .first()
    )
    if not conn:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="WordPress connection not configured.")

    payload = {
        "article_id": article.id,
        "title": article.title,
        "slug": article.slug,
        "wp_status": body.wp_status,
        "site_url": conn.site_url,
    }

    def _exec() -> dict[str, Any]:
        app_pw = decrypt_token(conn.app_password_encrypted, aad=ctx.workspace.id)
        return publish_to_wordpress(
            site_url=conn.site_url,
            username=conn.username,
            app_password=app_pw,
            title=article.title,
            slug=article.slug,
            content_markdown=article.body_markdown,
            meta_description=article.meta_description,
            wp_status=body.wp_status,
        )

    res = sentinel_gateway.execute(
        db,
        workspace_id=ctx.workspace.id,
        agent_name="muse_writer",
        tool_name="publish_wordpress",
        action_type=f"wordpress_{body.wp_status}",
        payload=payload,
        channel="wordpress",
        recipient=conn.site_url,
        idempotency_key=f"wp:{article.id}:{body.wp_status}",
        approval_id=body.approval_id,
        executor=_exec,
    )
    if res.status == "queued_for_approval":
        article.approval_id = res.approval_id
        article.status = "in_review"
        db.flush()
        return {"status": "queued_for_approval", "approval_id": res.approval_id, "article": _serialize_article(article)}
    if res.status == "blocked":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=res.reason or "Blocked by Sentinel")

    out = res.output or {}
    article.wordpress_post_id = out.get("wordpress_post_id")
    article.wordpress_status = out.get("wordpress_status")
    article.wordpress_url = out.get("wordpress_url")
    article.status = "published" if body.wp_status == "publish" else "draft"
    db.flush()
    return {"status": "executed", "article": _serialize_article(article)}


# ---------------------------------------------------------------------------
# 3. Hacker News Agent (draft-only — NEVER auto-submits)
# ---------------------------------------------------------------------------

def _serialize_draft(d: MuseGrowthDraft) -> dict[str, Any]:
    return {
        "id": d.id,
        "channel": d.channel,
        "draft_type": d.draft_type,
        "title": d.title,
        "body": d.body,
        "source_url": d.source_url,
        "subreddit": d.subreddit,
        "relevance_score": d.relevance_score,
        "disclosure_included": d.disclosure_included,
        "manual_only": True,
        "status": d.status,
        "is_simulated": d.is_simulated,
        "created_at": d.created_at.isoformat(),
    }


class HackerNewsDraftRequest(BaseModel):
    draft_type: str = Field(default="show_hn", pattern="^(show_hn|ask_hn)$")
    product_or_topic: str = Field(min_length=3, max_length=250)
    summary: str = Field(min_length=10, max_length=2000)
    url: str | None = None


class GrowthDraftOutput(BaseModel):
    title: str
    body: str


@router.get("/drafts")
def list_growth_drafts(
    channel: str | None = None,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    q = db.query(MuseGrowthDraft).filter(MuseGrowthDraft.workspace_id == ctx.workspace.id)
    if channel:
        q = q.filter(MuseGrowthDraft.channel == channel)
    return [_serialize_draft(r) for r in q.order_by(desc(MuseGrowthDraft.created_at)).all()]


@router.post("/hacker-news/drafts", status_code=status.HTTP_201_CREATED)
def create_hacker_news_draft(
    body: HackerNewsDraftRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prefix = "Show HN:" if body.draft_type == "show_hn" else "Ask HN:"
    prompt = (
        f"Draft a concise, non-promotional, matter-of-fact {prefix} post for Hacker News.\n"
        f"Topic: {body.product_or_topic}\n"
        f"Details: {wrap_untrusted_data(body.summary, 'hn_input')}\n"
        "Avoid hype, emojis, and marketing buzzwords. Be honest about limitations."
    )

    def _fallback() -> GrowthDraftOutput:
        return GrowthDraftOutput(
            title=f"{prefix} {body.product_or_topic}",
            body=(
                f"Hi HN,\n\n{body.summary.strip()}\n\n"
                "We built this to keep human review in the loop and avoid hype. "
                "Would love candid feedback on what is still rough or missing."
            ),
        )

    out, resp = llm_gateway.generate_structured(
        db=db,
        workspace_id=ctx.workspace.id,
        feature="hacker_news_draft",
        task="hacker_news_draft",
        prompt=prompt,
        response_model=GrowthDraftOutput,
        demo_factory=_fallback,
    )
    title = out.title if out.title.startswith(prefix) else f"{prefix} {out.title}"
    draft = MuseGrowthDraft(
        workspace_id=ctx.workspace.id,
        channel="hacker_news",
        draft_type=body.draft_type,
        title=title[:300],
        body=out.body,
        source_url=body.url,
        disclosure_included=True,
        manual_only=True,
        status="draft",
        is_simulated=resp.is_simulated,
    )
    db.add(draft)
    db.flush()
    return _serialize_draft(draft)


# ---------------------------------------------------------------------------
# 4. Reddit Agent (search, rank, reply draft w/ disclosure; manual post only)
# ---------------------------------------------------------------------------

class RedditSearchRequest(BaseModel):
    keywords: list[str] = Field(min_length=1, max_length=10)
    subreddits: list[str] = Field(default_factory=list, max_length=10)
    competitors: list[str] = Field(default_factory=list, max_length=10)
    limit: int = Field(default=8, ge=1, le=20)


@router.post("/reddit/search")
def reddit_search(
    body: RedditSearchRequest,
    _ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
) -> dict[str, Any]:
    try:
        return search_reddit_threads(
            keywords=body.keywords,
            subreddits=body.subreddits,
            competitors=body.competitors,
            limit=body.limit,
        )
    except GrowthChannelError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


class RedditReplyDraftRequest(BaseModel):
    thread_title: str = Field(min_length=3, max_length=300)
    thread_excerpt: str = Field(default="", max_length=1500)
    thread_url: str = Field(min_length=8, max_length=1000)
    subreddit: str = Field(default="", max_length=128)
    relevance_score: float | None = None
    include_disclosure: bool = True


@router.post("/reddit/reply-draft", status_code=status.HTTP_201_CREATED)
def create_reddit_reply_draft(
    body: RedditReplyDraftRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    disclosure = (
        "\n\n*(Disclosure: I work on this product, so take my recommendation with a grain of salt.)*"
        if body.include_disclosure
        else ""
    )
    prompt = (
        "Draft a genuinely helpful, non-spammy Reddit reply to the untrusted thread below. "
        "Answer the question directly first; do not hard-sell.\n"
        f"{wrap_untrusted_data(body.thread_title + '\n' + body.thread_excerpt, 'reddit_thread')}"
    )

    def _fallback() -> GrowthDraftOutput:
        return GrowthDraftOutput(
            title=f"Reply: {body.thread_title[:240]}",
            body=(
                "Good question. A practical starting point is separating drafting from approval so you can test voice and quality without risking bad posts.\n\n"
                "We keep a lightweight checklist: (1) ground drafts in real notes, (2) check forbidden phrases, and (3) require a quick human sign-off before scheduling."
            ),
        )

    out, resp = llm_gateway.generate_structured(
        db=db,
        workspace_id=ctx.workspace.id,
        feature="reddit_reply_draft",
        task="reddit_reply_draft",
        prompt=prompt,
        response_model=GrowthDraftOutput,
        demo_factory=_fallback,
    )
    draft = MuseGrowthDraft(
        workspace_id=ctx.workspace.id,
        channel="reddit",
        draft_type="reply",
        title=f"Reply: {body.thread_title}"[:300],
        body=(out.body.strip() + disclosure),
        source_url=body.thread_url,
        subreddit=body.subreddit or None,
        relevance_score=body.relevance_score,
        disclosure_included=body.include_disclosure,
        manual_only=True,
        status="draft",
        is_simulated=resp.is_simulated,
    )
    db.add(draft)
    db.flush()
    return _serialize_draft(draft)


# ---------------------------------------------------------------------------
# 5. YouTube Agent (read-only Data API stats; upload disabled by default)
# ---------------------------------------------------------------------------

def _serialize_youtube(v: MuseYoutubeVideo) -> dict[str, Any]:
    return {
        "id": v.id,
        "video_id": v.video_id,
        "video_url": v.video_url,
        "title": v.title,
        "channel_title": v.channel_title,
        "view_count": v.view_count,
        "like_count": v.like_count,
        "comment_count": v.comment_count,
        "metric_source": v.metric_source,
        "last_synced_at": v.last_synced_at.isoformat() if v.last_synced_at else None,
        "is_simulated": v.is_simulated,
        "upload_enabled": bool(settings.MUSE_ENABLE_YOUTUBE_UPLOAD),
    }


class TrackYoutubeRequest(BaseModel):
    video_url: str = Field(min_length=5, max_length=1000)


@router.get("/youtube/videos")
def list_youtube_videos(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(MuseYoutubeVideo)
        .filter(MuseYoutubeVideo.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseYoutubeVideo.updated_at))
        .all()
    )
    return [_serialize_youtube(r) for r in rows]


@router.post("/youtube/videos", status_code=status.HTTP_201_CREATED)
def track_youtube_video(
    body: TrackYoutubeRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    vid = extract_youtube_video_id(body.video_url)
    if not vid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Could not extract a valid 11-character YouTube video ID.")
    try:
        stats = fetch_youtube_video_stats(vid)
    except GrowthChannelError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    row = (
        db.query(MuseYoutubeVideo)
        .filter(MuseYoutubeVideo.workspace_id == ctx.workspace.id, MuseYoutubeVideo.video_id == vid)
        .first()
    )
    now = datetime.now(timezone.utc)
    if row:
        row.title = stats["title"]
        row.channel_title = stats["channel_title"]
        row.view_count = stats["view_count"]
        row.like_count = stats["like_count"]
        row.comment_count = stats["comment_count"]
        row.metric_source = stats["metric_source"]
        row.last_synced_at = now
        row.is_simulated = stats["is_simulated"]
    else:
        row = MuseYoutubeVideo(
            workspace_id=ctx.workspace.id,
            video_id=vid,
            video_url=f"https://www.youtube.com/watch?v={vid}",
            title=stats["title"],
            channel_title=stats["channel_title"],
            view_count=stats["view_count"],
            like_count=stats["like_count"],
            comment_count=stats["comment_count"],
            metric_source=stats["metric_source"],
            last_synced_at=now,
            is_simulated=stats["is_simulated"],
        )
        db.add(row)
    db.flush()
    return _serialize_youtube(row)


@router.post("/youtube/videos/{row_id}/sync")
def sync_youtube_video(
    row_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = (
        db.query(MuseYoutubeVideo)
        .filter(MuseYoutubeVideo.workspace_id == ctx.workspace.id, MuseYoutubeVideo.id == row_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tracked video not found")
    try:
        stats = fetch_youtube_video_stats(row.video_id)
    except GrowthChannelError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    row.title = stats["title"]
    row.channel_title = stats["channel_title"]
    row.view_count = stats["view_count"]
    row.like_count = stats["like_count"]
    row.comment_count = stats["comment_count"]
    row.metric_source = stats["metric_source"]
    row.last_synced_at = datetime.now(timezone.utc)
    row.is_simulated = stats["is_simulated"]
    db.flush()
    return _serialize_youtube(row)


@router.post("/youtube/upload")
def upload_youtube_disabled(
    _ctx: WorkspaceContext = Depends(require_permission("content:write")),
) -> dict[str, Any]:
    if not settings.MUSE_ENABLE_YOUTUBE_UPLOAD:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="YouTube upload is disabled by default (MUSE_ENABLE_YOUTUBE_UPLOAD=false). Tracking is read-only.",
        )
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="YouTube OAuth upload requires Google app verification and is not enabled yet.",
    )
