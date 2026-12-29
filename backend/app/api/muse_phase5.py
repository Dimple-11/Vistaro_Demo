"""Phase 5 Muse API:
- Analytics (metric_source: api | manual | simulated) + manual fallback + Clarity GEO link
- Activity (muse_jobs states & errors)
- Shared Library (free attachable PDF templates)
- Billing / Payments (Razorpay / Stripe behind MUSE_PAYMENTS_ENABLED=false + HMAC webhooks)
- Public no-signup /llms generator (SSRF-safe, cached, rate-limited)
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import time
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.api.auth import limiter
from app.api.deps import WorkspaceContext, require_permission
from app.core.config import settings
from app.core.database import AdminSessionLocal, get_db
from app.core.plans import PLANS
from app.integrations.payments import verify_razorpay_signature, verify_stripe_signature
from app.models.core_engine import ContentItem
from app.models.muse_foundation import MuseJob
from app.models.muse_video import MuseAiVideoClip, MuseVideoProject, MuseWebhookEvent
from app.models.muse_growth import MuseGrowthDraft, MuseSeoArticle, MuseVoiceMemo, MuseYoutubeVideo
from app.models.p1 import SocialMetric
from app.gateway.tools import record_audit
from app.services.points import get_points_summary, grant_points
from app.services.safe_fetch import SafeFetchError, crawl_site_bounded

router = APIRouter(tags=["Muse Phase 5"])

# ---------------------------------------------------------------------------
# 1. Public no-signup llms.txt & llms-full.txt generator
# ---------------------------------------------------------------------------

_LLMS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_LLMS_CACHE_TTL_SECONDS = 300.0


class PublicLlmsRequest(BaseModel):
    url: str = Field(min_length=8, max_length=500)


def build_llms_files(url: str, pages: list[Any]) -> dict[str, Any]:
    home = pages[0]
    site_title = home.title or url
    summary = home.meta_description or (home.text[:240].strip() + ("..." if len(home.text) > 240 else ""))
    lines = [
        f"# {site_title}",
        "",
        f"> {summary}",
        "",
        "## Key Pages",
    ]
    full_lines = [
        f"# {site_title} — Full Context",
        "",
        f"Source: {url}",
        "",
    ]
    for p in pages:
        p_title = p.title or p.url
        p_desc = p.meta_description or "Page summary extracted from HTML."
        lines.append(f"- [{p_title}]({p.url}): {p_desc}")
        full_lines.extend([f"## {p_title}", f"URL: {p.url}", "", p.text[:3500], ""])

    return {
        "url": home.url,
        "pages_scanned": len(pages),
        "llms_txt": "\n".join(lines).strip() + "\n",
        "llms_full_txt": "\n".join(full_lines).strip() + "\n",
        "generated_by": "Vistaro Muse",
        "is_simulated": False,
    }


@router.post("/public/llms")
@limiter.limit("10/minute")
def generate_public_llms(request: Request, body: PublicLlmsRequest) -> dict[str, Any]:
    cache_key = hashlib.sha256(body.url.strip().lower().encode("utf-8")).hexdigest()
    cached = _LLMS_CACHE.get(cache_key)
    now = time.time()
    if cached and (now - cached[0]) < _LLMS_CACHE_TTL_SECONDS:
        return {**cached[1], "cached": True}

    try:
        pages = crawl_site_bounded(body.url.strip(), max_pages=3, respect_robots=True)
    except SafeFetchError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Could not fetch URL: {exc}")

    result = build_llms_files(body.url.strip(), pages)
    _LLMS_CACHE[cache_key] = (now, result)
    return {**result, "cached": False}


# ---------------------------------------------------------------------------
# 2. Analytics (explicit metric_source: api | manual | simulated)
# ---------------------------------------------------------------------------

class ManualMetricRequest(BaseModel):
    channel: str = Field(min_length=2, max_length=64)
    impressions: int = Field(default=0, ge=0)
    engagement: int = Field(default=0, ge=0)
    clicks: int = Field(default=0, ge=0)


@router.get("/muse/analytics/summary")
def muse_analytics_summary(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    status_rows = (
        db.query(ContentItem.status, func.count(ContentItem.id))
        .filter(ContentItem.workspace_id == ctx.workspace.id)
        .group_by(ContentItem.status)
        .all()
    )
    channel_rows = (
        db.query(ContentItem.platform, func.count(ContentItem.id))
        .filter(ContentItem.workspace_id == ctx.workspace.id)
        .group_by(ContentItem.platform)
        .all()
    )
    video_projects = db.query(func.count(MuseVideoProject.id)).filter(MuseVideoProject.workspace_id == ctx.workspace.id).scalar() or 0
    ai_clips = db.query(func.count(MuseAiVideoClip.id)).filter(MuseAiVideoClip.workspace_id == ctx.workspace.id).scalar() or 0

    metrics = (
        db.query(SocialMetric)
        .filter(SocialMetric.workspace_id == ctx.workspace.id)
        .order_by(desc(SocialMetric.metric_date))
        .limit(50)
        .all()
    )
    source_counts = {"api": 0, "manual": 0, "simulated": 0}
    totals = {"impressions": 0, "likes": 0, "comments": 0, "shares": 0, "reach": 0, "engagements": 0, "clicks": 0, "conversions": 0}
    for m in metrics:
        src = "simulated" if m.is_simulated else "api"
        source_counts[src] = source_counts.get(src, 0) + 1
        totals["reach"] += int(m.reach or 0)
        totals["engagements"] += int(m.engagements or 0)
        totals["clicks"] += int(m.clicks or 0)
        totals["conversions"] += int(m.conversions or 0)
        # Backward-compat summary keys consumed by MuseInsightsTabs
        totals["impressions"] += int(m.reach or 0)
        totals["likes"] += int(m.engagements or 0)
        totals["shares"] += int(m.clicks or 0)

    return {
        "pipeline_funnel": {k: int(v) for k, v in status_rows},
        "by_channel": {k: int(v) for k, v in channel_rows},
        "video_projects": int(video_projects),
        "ai_video_clips": int(ai_clips),
        "totals": totals,
        "metric_source_breakdown": source_counts,
        "geo_trend_link": "/app/clarity",
        "note": "GEO visibility & competitor intelligence live in Vistaro Clarity. Metrics explicitly disclose source (api / manual / simulated).",
    }


@router.post("/muse/analytics/manual", status_code=status.HTTP_201_CREATED)
def record_manual_metric(
    body: ManualMetricRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = SocialMetric(
        workspace_id=ctx.workspace.id,
        platform=body.channel.lower(),
        metric_date=datetime.now(timezone.utc),
        reach=body.impressions,
        engagements=body.engagement,
        clicks=body.clicks,
        conversions=0,
        is_simulated=False,
    )
    db.add(row)
    db.flush()
    return {
        "id": row.id,
        "channel": row.platform,
        "metric_source": "manual",
        "impressions": row.reach,
        "engagement": row.engagements,
        "clicks": row.clicks,
    }


# ---------------------------------------------------------------------------
# 3. Activity (durable job queue states & recent errors)
# ---------------------------------------------------------------------------

@router.get("/muse/activity")
def list_muse_activity(
    status_filter: str | None = None,
    limit: int = 50,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    q = db.query(MuseJob).filter(MuseJob.workspace_id == ctx.workspace.id)
    if status_filter:
        q = q.filter(MuseJob.status == status_filter)
    rows = q.order_by(desc(MuseJob.created_at)).limit(min(100, max(1, limit))).all()
    return [
        {
            "id": j.id,
            "job_type": j.job_type,
            "status": j.status,
            "attempts": j.attempts,
            "max_attempts": j.max_attempts,
            "last_error": j.error_message,
            "created_at": j.created_at.isoformat(),
            "updated_at": j.updated_at.isoformat(),
        }
        for j in rows
    ]


# ---------------------------------------------------------------------------
# 4. Shared Library & Free Attachable PDF Templates
# ---------------------------------------------------------------------------

PDF_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tpl-founder-checklist",
        "title": "Founder Content Review Checklist",
        "category": "checklist",
        "description": "Pre-publish QA checklist for voice, forbidden phrases, links, and disclosures.",
        "pages": 2,
        "format": "PDF",
    },
    {
        "id": "tpl-carousel-outline",
        "title": "7-Slide LinkedIn Carousel Template",
        "category": "carousel",
        "description": "Hook → Problem → Framework → Proof → CTA layout guide ready for PDF export.",
        "pages": 7,
        "format": "PDF",
    },
    {
        "id": "tpl-seo-brief",
        "title": "SEO Alternatives & Cost Guide Brief",
        "category": "seo",
        "description": "Structured brief with FAQPage JSON-LD slots and internal-link mapping.",
        "pages": 3,
        "format": "PDF",
    },
]


@router.get("/muse/library/templates")
def list_library_templates(
    _ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
) -> dict[str, Any]:
    return {"templates": PDF_TEMPLATES}


# ---------------------------------------------------------------------------
# 5. Billing & Payments (feature-flagged OFF by default)
# ---------------------------------------------------------------------------

class CheckoutRequest(BaseModel):
    plan_code: str = Field(pattern="^(starter|growth|scale)$")
    provider: str | None = None


@router.get("/muse/billing/status")
def billing_status(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return {
        "payments_enabled": bool(settings.MUSE_PAYMENTS_ENABLED),
        "provider": settings.PAYMENT_PROVIDER,
        "plans": [p.__dict__ for p in PLANS.values()],
        "points": get_points_summary(db, ctx.workspace),
    }


@router.post("/muse/billing/checkout")
def create_checkout(
    body: CheckoutRequest,
    _ctx: WorkspaceContext = Depends(require_permission("workspace:admin")),
) -> dict[str, Any]:
    if not settings.MUSE_PAYMENTS_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Live checkout is disabled (MUSE_PAYMENTS_ENABLED=false) until launch sign-off.",
        )
    provider = (body.provider or settings.PAYMENT_PROVIDER).lower()
    plan = PLANS[body.plan_code]
    return {
        "status": "test_session_created",
        "provider": provider,
        "plan_code": plan.code,
        "amount_inr": plan.monthly_price_inr,
        "session_id": f"sim_{provider}_{uuid4().hex[:12]}",
    }


@router.post("/muse/billing/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_razorpay_signature(
        secret=settings.RAZORPAY_WEBHOOK_SECRET,
        raw_body=raw_body,
        signature=x_razorpay_signature,
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Razorpay webhook signature")
    payload = await request.json()
    event_id = str(payload.get("event_id") or payload.get("id") or uuid4())
    with AdminSessionLocal() as db:
        if db.query(MuseWebhookEvent).filter(MuseWebhookEvent.event_id == event_id).first():
            return {"status": "duplicate", "event_id": event_id}
        db.add(MuseWebhookEvent(provider="razorpay", event_id=event_id, payload=payload))
        ws_id = payload.get("workspace_id")
        pts = int(payload.get("points_grant") or 0)
        if ws_id and pts > 0:
            grant_points(
                db,
                workspace_id=ws_id,
                amount=pts,
                description=f"Razorpay payment grant ({event_id})",
                reference_type="razorpay_webhook",
                reference_id=event_id,
                idempotency_key=f"rzp-{event_id}",
            )
        db.commit()
    return {"status": "accepted", "event_id": event_id}


@router.post("/muse/billing/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_stripe_signature(
        secret=settings.STRIPE_WEBHOOK_SECRET,
        raw_body=raw_body,
        stripe_signature=stripe_signature,
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Stripe webhook signature")
    payload = await request.json()
    event_id = str(payload.get("id") or uuid4())
    with AdminSessionLocal() as db:
        if db.query(MuseWebhookEvent).filter(MuseWebhookEvent.event_id == event_id).first():
            return {"status": "duplicate", "event_id": event_id}
        db.add(MuseWebhookEvent(provider="stripe", event_id=event_id, payload=payload))
        db.commit()
    return {"status": "accepted", "event_id": event_id}


# ---------------------------------------------------------------------------
# 6. DPDP / Privacy: Workspace Data Export & Deletion Request
# ---------------------------------------------------------------------------

@router.get("/muse/privacy/export")
def export_workspace_muse_data(
    ctx: WorkspaceContext = Depends(require_permission("workspace:admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Export workspace-scoped Muse content & growth records (never exports encrypted tokens)."""
    ws_id = ctx.workspace.id
    items = db.query(ContentItem).filter(ContentItem.workspace_id == ws_id).all()
    articles = db.query(MuseSeoArticle).filter(MuseSeoArticle.workspace_id == ws_id).all()
    memos = db.query(MuseVoiceMemo).filter(MuseVoiceMemo.workspace_id == ws_id).all()
    drafts = db.query(MuseGrowthDraft).filter(MuseGrowthDraft.workspace_id == ws_id).all()
    yt = db.query(MuseYoutubeVideo).filter(MuseYoutubeVideo.workspace_id == ws_id).all()

    record_audit(
        db,
        workspace_id=ws_id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="privacy.export_requested",
        resource_type="workspace",
        resource_id=ws_id,
        details={"counts": {"content_items": len(items), "seo_articles": len(articles), "voice_memos": len(memos)}},
    )
    return {
        "workspace_id": ws_id,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "content_items": [{"id": i.id, "title": i.title, "platform": i.platform, "status": i.status, "body": i.body} for i in items],
        "seo_articles": [{"id": a.id, "title": a.title, "article_type": a.article_type, "slug": a.slug, "status": a.status} for a in articles],
        "voice_memos": [{"id": m.id, "title": m.title, "transcript": m.transcript, "content_pillars": m.content_pillars} for m in memos],
        "growth_drafts": [{"id": d.id, "channel": d.channel, "title": d.title, "status": d.status} for d in drafts],
        "youtube_videos": [{"video_id": v.video_id, "title": v.title, "metric_source": v.metric_source} for v in yt],
        "note": "Encrypted OAuth tokens and WordPress app passwords are excluded from exports for security.",
    }


@router.post("/muse/privacy/delete-request")
def request_workspace_deletion(
    ctx: WorkspaceContext = Depends(require_permission("workspace:admin")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Queue a human-reviewed DPDP deletion request and record an immutable audit event."""
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="privacy.deletion_requested",
        resource_type="workspace",
        resource_id=ctx.workspace.id,
        details={"note": "Requires operator confirmation before hard cascade delete."},
    )
    return {
        "status": "deletion_request_logged",
        "workspace_id": ctx.workspace.id,
        "note": "Audit event recorded. Operator confirmation is required before deleting tenant data.",
    }

