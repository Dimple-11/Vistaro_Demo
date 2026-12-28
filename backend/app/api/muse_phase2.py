"""Phase 2 Muse API router: URL onboarding, CMO Plan & chat, sub-brands & versioned voices,
batch/pack generation, Campaigns, Autopilot, Clone a Post, stock/AI images, Calendar, Board comments,
and Social OAuth (LinkedIn & X).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.muse_agent import clone_post_original, generate_content_draft
from app.api.deps import WorkspaceContext, require_permission
from app.api.muse import _serialize_content
from app.core.config import settings
from app.core.database import get_db
from app.core.encryption import decrypt_token, encrypt_token
from app.core.plans import get_plan_limits, get_points_cost
from app.gateway.tools import compute_content_hash, record_audit
from app.integrations.images import FAL_IMAGE_MODELS, generate_ai_image, search_stock_images
from app.integrations.social_publishers import (
    SocialPublishError,
    build_oauth_authorize_url,
    exchange_oauth_code,
    generate_pkce_pair,
    get_platform_config_status,
)
from app.models.core_engine import CalendarEntry, Campaign, ContentItem
from app.models.muse_core import (
    MuseAutopilotConfig,
    MuseAutopilotRun,
    MuseCmoMessage,
    MuseContentComment,
    MuseMediaAsset,
    MuseOnboardingRun,
    MuseSubBrand,
    MuseVoiceProfile,
    OAuthState,
)
from app.models.muse_foundation import SocialConnection
from app.services.brand_context import brand_context_provider
from app.services.brand_validator import validate_against_voice
from app.services.events import emit_event
from app.services.jobs import enqueue_job
from app.services.muse_autopilot import run_autopilot_config
from app.services.muse_onboarding import (
    build_cmo_recommendations,
    generate_cmo_chat_reply,
    generate_onboarding_deliverable,
)
from app.services.points import commit_hold, hold_points, refund_hold
from app.services.safe_fetch import SafeFetchError, build_seo_snapshot, crawl_site_bounded, extract_page, safe_fetch_html

router = APIRouter(prefix="/muse", tags=["Muse Phase 2"])


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80] or f"brand-{uuid4().hex[:6]}"


# ---------------------------------------------------------------------------
# 1. URL Onboarding & Review/Save
# ---------------------------------------------------------------------------

class UrlOnboardingRequest(BaseModel):
    website_url: str = Field(min_length=4, max_length=1000)
    max_pages: int = Field(default=1, ge=1, le=5)


class SaveOnboardingRunRequest(BaseModel):
    business_name: str = Field(min_length=2, max_length=255)
    business_summary: str = ""
    target_audience: str = ""
    language: str = "en"
    tone: str = ""
    persona: str = ""
    vocabulary: list[str] = Field(default_factory=list)
    preferred_phrases: list[str] = Field(default_factory=list)
    forbidden_phrases: list[str] = Field(default_factory=list)
    guidelines: str = ""


def _serialize_onboarding_run(r: MuseOnboardingRun) -> dict[str, Any]:
    return {
        "id": r.id,
        "website_url": r.website_url,
        "pages_fetched": r.pages_fetched,
        "status": r.status,
        "profile": r.profile,
        "voice_guide": r.voice_guide,
        "inferred_competitors": r.inferred_competitors,
        "channel_strategy_30d": r.channel_strategy_30d,
        "seo_snapshot": r.seo_snapshot,
        "saved_sub_brand_id": r.saved_sub_brand_id,
        "is_simulated": r.is_simulated,
        "created_at": r.created_at.isoformat(),
    }


@router.post("/onboarding/analyze", status_code=status.HTTP_201_CREATED)
def analyze_website_onboarding(
    body: UrlOnboardingRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    url = body.website_url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    try:
        pages = crawl_site_bounded(url, max_pages=body.max_pages)
    except SafeFetchError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    seo = build_seo_snapshot(pages)
    deliverable, is_sim = generate_onboarding_deliverable(db, workspace_id=ctx.workspace.id, pages=pages)
    run = MuseOnboardingRun(
        workspace_id=ctx.workspace.id,
        website_url=pages[0].url,
        pages_fetched=len(pages),
        status="draft",
        profile={
            "business_name": deliverable.business_name,
            "business_summary": deliverable.business_summary,
            "target_audience": deliverable.target_audience,
            "key_offerings": deliverable.key_offerings,
        },
        voice_guide={
            "tone": deliverable.tone,
            "persona": deliverable.persona,
            "vocabulary": deliverable.vocabulary,
            "preferred_phrases": deliverable.preferred_phrases,
            "forbidden_phrases": deliverable.forbidden_phrases,
            "guidelines": deliverable.guidelines,
        },
        inferred_competitors=[c.model_dump() for c in deliverable.inferred_competitors],
        channel_strategy_30d=[s.model_dump() for s in deliverable.channel_strategy_30d],
        seo_snapshot=seo,
        is_simulated=is_sim,
    )
    db.add(run)
    db.flush()
    return _serialize_onboarding_run(run)


@router.get("/onboarding/runs")
def list_onboarding_runs(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(MuseOnboardingRun)
        .filter(MuseOnboardingRun.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseOnboardingRun.created_at))
        .limit(10)
        .all()
    )
    return [_serialize_onboarding_run(r) for r in rows]


@router.post("/onboarding/runs/{run_id}/save")
def save_onboarding_run(
    run_id: str,
    body: SaveOnboardingRunRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = (
        db.query(MuseOnboardingRun)
        .filter(MuseOnboardingRun.workspace_id == ctx.workspace.id, MuseOnboardingRun.id == run_id)
        .first()
    )
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Onboarding run not found")

    slug = _slugify(body.business_name)
    sub_brand = (
        db.query(MuseSubBrand)
        .filter(MuseSubBrand.workspace_id == ctx.workspace.id, MuseSubBrand.slug == slug)
        .first()
    )
    if not sub_brand:
        has_default = db.query(MuseSubBrand).filter(MuseSubBrand.workspace_id == ctx.workspace.id, MuseSubBrand.is_default.is_(True)).first()
        sub_brand = MuseSubBrand(
            workspace_id=ctx.workspace.id,
            name=body.business_name.strip(),
            slug=slug,
            description=body.business_summary,
            is_default=has_default is None,
        )
        db.add(sub_brand)
        db.flush()

    latest_v = (
        db.query(MuseVoiceProfile)
        .filter(
            MuseVoiceProfile.workspace_id == ctx.workspace.id,
            MuseVoiceProfile.sub_brand_id == sub_brand.id,
            MuseVoiceProfile.language == body.language,
        )
        .order_by(desc(MuseVoiceProfile.version))
        .first()
    )
    next_version = (latest_v.version + 1) if latest_v else 1
    if latest_v:
        latest_v.is_active = False

    vp = MuseVoiceProfile(
        workspace_id=ctx.workspace.id,
        sub_brand_id=sub_brand.id,
        language=body.language,
        version=next_version,
        is_active=True,
        tone=body.tone,
        persona=body.persona,
        target_audience=body.target_audience,
        vocabulary=body.vocabulary,
        preferred_phrases=body.preferred_phrases,
        forbidden_phrases=body.forbidden_phrases,
        guidelines=body.guidelines,
        source="onboarding",
    )
    db.add(vp)
    run.status = "saved"
    run.saved_sub_brand_id = sub_brand.id
    db.flush()

    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="muse.onboarding_saved",
        resource_type="muse_sub_brand",
        resource_id=sub_brand.id,
        details={"voice_version": next_version, "language": body.language},
    )
    return {"sub_brand_id": sub_brand.id, "voice_profile_id": vp.id, "voice_version": vp.version, "status": "saved"}


# ---------------------------------------------------------------------------
# 2. CMO Plan & AI CMO Chat
# ---------------------------------------------------------------------------

class CmoChatRequest(BaseModel):
    message: str = Field(min_length=2, max_length=2000)


@router.get("/cmo/plan")
def get_cmo_plan(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return build_cmo_recommendations(db, workspace=ctx.workspace)


@router.get("/cmo/chat")
def list_cmo_chat(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(MuseCmoMessage)
        .filter(MuseCmoMessage.workspace_id == ctx.workspace.id)
        .order_by(MuseCmoMessage.created_at.asc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "is_simulated": m.is_simulated,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


@router.post("/cmo/chat")
def send_cmo_chat(
    body: CmoChatRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plan = build_cmo_recommendations(db, workspace=ctx.workspace)
    user_msg = MuseCmoMessage(
        workspace_id=ctx.workspace.id,
        role="user",
        content=body.message.strip(),
        context_snapshot=plan["pipeline"],
        is_simulated=False,
    )
    db.add(user_msg)
    reply_text, is_sim = generate_cmo_chat_reply(db, workspace=ctx.workspace, user_message=body.message.strip(), pipeline=plan["pipeline"])
    assistant_msg = MuseCmoMessage(
        workspace_id=ctx.workspace.id,
        role="assistant",
        content=reply_text,
        context_snapshot=plan["pipeline"],
        is_simulated=is_sim,
    )
    db.add(assistant_msg)
    db.flush()
    return {
        "user_message": {"id": user_msg.id, "role": "user", "content": user_msg.content, "created_at": user_msg.created_at.isoformat()},
        "assistant_message": {
            "id": assistant_msg.id,
            "role": "assistant",
            "content": assistant_msg.content,
            "is_simulated": assistant_msg.is_simulated,
            "created_at": assistant_msg.created_at.isoformat(),
        },
    }


# ---------------------------------------------------------------------------
# 3. Sub-brands & Versioned Per-Language Voice Profiles
# ---------------------------------------------------------------------------

class SubBrandCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    description: str = ""
    colors: list[str] = Field(default_factory=list)
    social_handles: dict[str, str] = Field(default_factory=dict)
    custom_fields: dict[str, str] = Field(default_factory=dict)


class VoiceProfileCreateRequest(BaseModel):
    language: str = Field(default="en", max_length=32)
    tone: str = Field(min_length=2, max_length=255)
    persona: str = ""
    target_audience: str = ""
    vocabulary: list[str] = Field(default_factory=list)
    preferred_phrases: list[str] = Field(default_factory=list)
    forbidden_phrases: list[str] = Field(default_factory=list)
    guidelines: str = ""
    sample_posts: list[str] = Field(default_factory=list)


class ValidateVoiceRequest(BaseModel):
    text: str
    preferred_phrases: list[str] = Field(default_factory=list)
    forbidden_phrases: list[str] = Field(default_factory=list)


@router.get("/brands")
def list_sub_brands(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    brands = (
        db.query(MuseSubBrand)
        .filter(MuseSubBrand.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseSubBrand.is_default), MuseSubBrand.name.asc())
        .all()
    )
    out = []
    for b in brands:
        voices = (
            db.query(MuseVoiceProfile)
            .filter(MuseVoiceProfile.workspace_id == ctx.workspace.id, MuseVoiceProfile.sub_brand_id == b.id)
            .order_by(MuseVoiceProfile.language.asc(), desc(MuseVoiceProfile.version))
            .all()
        )
        out.append(
            {
                "id": b.id,
                "name": b.name,
                "slug": b.slug,
                "description": b.description,
                "is_default": b.is_default,
                "colors": b.colors,
                "assets": b.assets,
                "social_handles": b.social_handles,
                "custom_fields": b.custom_fields,
                "voices": [
                    {
                        "id": v.id,
                        "language": v.language,
                        "version": v.version,
                        "is_active": v.is_active,
                        "tone": v.tone,
                        "persona": v.persona,
                        "target_audience": v.target_audience,
                        "vocabulary": v.vocabulary,
                        "preferred_phrases": v.preferred_phrases,
                        "forbidden_phrases": v.forbidden_phrases,
                        "guidelines": v.guidelines,
                        "sample_posts": v.sample_posts,
                        "source": v.source,
                        "updated_at": v.updated_at.isoformat(),
                    }
                    for v in voices
                ],
            }
        )
    return out


@router.post("/brands", status_code=status.HTTP_201_CREATED)
def create_sub_brand(
    body: SubBrandCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    slug = _slugify(body.name)
    exists = db.query(MuseSubBrand).filter(MuseSubBrand.workspace_id == ctx.workspace.id, MuseSubBrand.slug == slug).first()
    if exists:
        slug = f"{slug}-{uuid4().hex[:4]}"
    has_default = db.query(MuseSubBrand).filter(MuseSubBrand.workspace_id == ctx.workspace.id, MuseSubBrand.is_default.is_(True)).first()
    b = MuseSubBrand(
        workspace_id=ctx.workspace.id,
        name=body.name.strip(),
        slug=slug,
        description=body.description,
        is_default=has_default is None,
        colors=body.colors,
        social_handles=body.social_handles,
        custom_fields=body.custom_fields,
    )
    db.add(b)
    db.flush()
    return {"id": b.id, "name": b.name, "slug": b.slug, "is_default": b.is_default}


@router.post("/brands/{sub_brand_id}/voices", status_code=status.HTTP_201_CREATED)
def create_voice_version(
    sub_brand_id: str,
    body: VoiceProfileCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    sb = db.query(MuseSubBrand).filter(MuseSubBrand.workspace_id == ctx.workspace.id, MuseSubBrand.id == sub_brand_id).first()
    if not sb:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sub-brand not found")
    latest = (
        db.query(MuseVoiceProfile)
        .filter(
            MuseVoiceProfile.workspace_id == ctx.workspace.id,
            MuseVoiceProfile.sub_brand_id == sub_brand_id,
            MuseVoiceProfile.language == body.language,
        )
        .order_by(desc(MuseVoiceProfile.version))
        .first()
    )
    next_version = (latest.version + 1) if latest else 1
    if latest:
        latest.is_active = False
    vp = MuseVoiceProfile(
        workspace_id=ctx.workspace.id,
        sub_brand_id=sub_brand_id,
        language=body.language,
        version=next_version,
        is_active=True,
        tone=body.tone,
        persona=body.persona,
        target_audience=body.target_audience,
        vocabulary=body.vocabulary,
        preferred_phrases=body.preferred_phrases,
        forbidden_phrases=body.forbidden_phrases,
        guidelines=body.guidelines,
        sample_posts=body.sample_posts,
        source="manual",
    )
    db.add(vp)
    db.flush()
    emit_event(
        db,
        workspace_id=ctx.workspace.id,
        event_type="brand.voice.updated",
        aggregate_type="muse_voice_profile",
        aggregate_id=vp.id,
        payload={"sub_brand_id": sub_brand_id, "language": body.language, "version": next_version},
        idempotency_key=f"brand.voice.updated:{vp.id}",
    )
    return {"id": vp.id, "language": vp.language, "version": vp.version, "is_active": vp.is_active}


@router.post("/voices/validate")
def validate_voice_text(
    body: ValidateVoiceRequest,
    _ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
) -> dict[str, Any]:
    res = validate_against_voice(body.text, preferred_phrases=body.preferred_phrases, forbidden_phrases=body.forbidden_phrases)
    return {"score": res.score, "passed": res.passed, "violations": res.violations, "matched_preferred": res.matched_preferred}


# ---------------------------------------------------------------------------
# 4. Batch, Content Pack, Clone a Post, Images & Media
# ---------------------------------------------------------------------------

class BatchGenerateRequest(BaseModel):
    ideas: list[str] = Field(min_length=1, max_length=10)
    platform: str = "linkedin"
    language: str = "en"
    content_type: str = "post"
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None


class ContentPackRequest(BaseModel):
    brief: str = Field(min_length=3, max_length=2000)
    language: str = "en"
    channels: list[str] = Field(default_factory=lambda: ["linkedin", "x", "instagram", "reel_script", "carousel", "newsletter"])
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None


class ClonePostRequest(BaseModel):
    reference_url: str | None = None
    reference_text: str = ""
    topic_override: str = ""
    platform: str = "linkedin"
    language: str = "en"
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None


class GenerateImageRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=1000)
    model_key: str = Field(default="flux")
    content_item_id: str | None = None


@router.post("/generate/batch", status_code=status.HTTP_201_CREATED)
def generate_batch_posts(
    body: BatchGenerateRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    brand_ctx = brand_context_provider.resolve(
        db, workspace_id=ctx.workspace.id, language=body.language, sub_brand_id=body.sub_brand_id, voice_profile_id=body.voice_profile_id
    )
    created: list[dict[str, Any]] = []
    for idea in body.ideas:
        cleaned = idea.strip()
        if not cleaned:
            continue
        draft = generate_content_draft(
            db,
            workspace_id=ctx.workspace.id,
            brief=cleaned,
            content_type=body.content_type,
            language=body.language,
            platform=body.platform,
            voice=brand_ctx.tone,
            persona=brand_ctx.persona,
            target_audience=brand_ctx.target_audience,
            guidelines=brand_ctx.guidelines,
            words_to_use=brand_ctx.preferred_phrases,
            words_to_avoid=brand_ctx.forbidden_phrases,
            feature="batch_generate",
        )
        item = ContentItem(
            workspace_id=ctx.workspace.id,
            sub_brand_id=brand_ctx.sub_brand_id,
            voice_profile_id=brand_ctx.voice_profile_id,
            voice_profile_version=brand_ctx.voice_version,
            title=cleaned[:120],
            content_type=body.content_type,
            language=body.language,
            platform=body.platform,
            body=draft["body"],
            variants=draft["variants"],
            brand_check_score=draft["brand_check_score"],
            forbidden_violations=draft["forbidden_violations"],
            brief_source="batch",
            status="draft",
            content_hash=compute_content_hash({"title": cleaned[:120], "body": draft["body"], "platform": body.platform}),
            history=[{"version": 1, "body": draft["body"], "at": datetime.now(timezone.utc).isoformat()}],
            is_simulated=draft["is_simulated"],
        )
        db.add(item)
        db.flush()
        created.append(_serialize_content(item))
    return created


@router.post("/generate/pack", status_code=status.HTTP_201_CREATED)
def generate_content_pack(
    body: ContentPackRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    brand_ctx = brand_context_provider.resolve(
        db, workspace_id=ctx.workspace.id, language=body.language, sub_brand_id=body.sub_brand_id, voice_profile_id=body.voice_profile_id
    )
    created: list[dict[str, Any]] = []
    for ch in body.channels[:6]:
        ctype = ch if ch in ("reel_script", "carousel", "newsletter") else "post"
        plat = ch if ch in ("linkedin", "x", "instagram") else ("instagram" if ch in ("reel_script", "carousel") else "email")
        draft = generate_content_draft(
            db,
            workspace_id=ctx.workspace.id,
            brief=body.brief,
            content_type=ctype,
            language=body.language,
            platform=plat,
            voice=brand_ctx.tone,
            persona=brand_ctx.persona,
            target_audience=brand_ctx.target_audience,
            guidelines=brand_ctx.guidelines,
            words_to_use=brand_ctx.preferred_phrases,
            words_to_avoid=brand_ctx.forbidden_phrases,
            feature="content_pack",
        )
        title = f"[{ch.replace('_', ' ').title()}] {body.brief[:80]}"
        item = ContentItem(
            workspace_id=ctx.workspace.id,
            sub_brand_id=brand_ctx.sub_brand_id,
            voice_profile_id=brand_ctx.voice_profile_id,
            voice_profile_version=brand_ctx.voice_version,
            title=title,
            content_type=ctype,
            language=body.language,
            platform=plat,
            body=draft["body"],
            variants=draft["variants"],
            brand_check_score=draft["brand_check_score"],
            forbidden_violations=draft["forbidden_violations"],
            brief_source="content_pack",
            category="pack",
            status="draft",
            content_hash=compute_content_hash({"title": title, "body": draft["body"], "platform": plat}),
            history=[{"version": 1, "body": draft["body"], "at": datetime.now(timezone.utc).isoformat()}],
            is_simulated=draft["is_simulated"],
        )
        db.add(item)
        db.flush()
        created.append(_serialize_content(item))
    return created


@router.post("/studio/clone", status_code=status.HTTP_201_CREATED)
def studio_clone_post(
    body: ClonePostRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    ref_text = body.reference_text.strip()
    ref_url: str | None = None
    if body.reference_url:
        try:
            final_url, code, html = safe_fetch_html(body.reference_url.strip())
            page = extract_page(final_url, code, html, max_text_chars=4000)
            ref_text = ref_text or f"{page.title}\n{page.text}".strip()
            ref_url = final_url
        except SafeFetchError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not fetch reference URL: {exc}")
    if len(ref_text) < 10:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide reference text or a reachable reference URL.")

    brand_ctx = brand_context_provider.resolve(
        db, workspace_id=ctx.workspace.id, language=body.language, sub_brand_id=body.sub_brand_id, voice_profile_id=body.voice_profile_id
    )
    cloned = clone_post_original(
        db,
        workspace_id=ctx.workspace.id,
        reference_text=ref_text,
        topic_override=body.topic_override,
        platform=body.platform,
        language=body.language,
        voice=brand_ctx.tone,
        words_to_use=brand_ctx.preferred_phrases,
        words_to_avoid=brand_ctx.forbidden_phrases,
    )
    title = f"Cloned: {(body.topic_override or 'Original rewrite')[:80]}"
    item = ContentItem(
        workspace_id=ctx.workspace.id,
        sub_brand_id=brand_ctx.sub_brand_id,
        voice_profile_id=brand_ctx.voice_profile_id,
        voice_profile_version=brand_ctx.voice_version,
        title=title,
        content_type="post",
        language=body.language,
        platform=body.platform,
        body=cloned["body"],
        variants=[{"label": "Cloned Original", "body": cloned["body"]}],
        brand_check_score=cloned["brand_check_score"],
        forbidden_violations=cloned["forbidden_violations"],
        brief_source="clone_post",
        category="cloned",
        reference_url=ref_url,
        similarity_score=cloned["similarity_score"],
        status="draft",
        content_hash=compute_content_hash({"title": title, "body": cloned["body"], "platform": body.platform}),
        history=[{"version": 1, "body": cloned["body"], "at": datetime.now(timezone.utc).isoformat()}],
        is_simulated=cloned["is_simulated"],
    )
    db.add(item)
    db.flush()
    return {
        "item": _serialize_content(item),
        "similarity_score": cloned["similarity_score"],
        "is_original": cloned["is_original"],
    }


@router.get("/images/search")
def search_images(
    q: str = Query(min_length=2, max_length=200),
    limit: int = Query(default=8, ge=1, le=20),
    _ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
) -> dict[str, Any]:
    return search_stock_images(q, limit=limit)


@router.post("/images/generate", status_code=status.HTTP_201_CREATED)
def create_ai_image(
    body: GenerateImageRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if body.model_key not in FAL_IMAGE_MODELS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported image model")
    cost_action = FAL_IMAGE_MODELS[body.model_key]["points_action"]
    cost = get_points_cost(cost_action)

    # Atomic Points hold -> generate -> commit (or refund on any failure!)
    hold = hold_points(
        db,
        workspace_id=ctx.workspace.id,
        amount=cost,
        description=f"AI image ({body.model_key}): {body.prompt[:60]}",
        reference_type="media_asset",
        reference_id=str(uuid4()),
    )
    try:
        img = generate_ai_image(body.prompt, model_key=body.model_key)
        commit_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id)
    except Exception as exc:
        refund_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id, reason="Image generation failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    asset = MuseMediaAsset(
        workspace_id=ctx.workspace.id,
        content_item_id=body.content_item_id,
        asset_type="ai_image",
        provider=img["provider"],
        model=img["model"],
        prompt=body.prompt,
        url=img["url"],
        thumbnail_url=img["thumbnail_url"],
        license_name=img["license_name"],
        attribution_text=img["attribution_text"],
        width=img["width"],
        height=img["height"],
        points_hold_id=hold.hold_id,
        points_cost=cost,
        status="ready",
        is_simulated=img["is_simulated"],
    )
    db.add(asset)
    db.flush()
    return {
        "id": asset.id,
        "url": asset.url,
        "thumbnail_url": asset.thumbnail_url,
        "provider": asset.provider,
        "model": asset.model,
        "license_name": asset.license_name,
        "attribution_text": asset.attribution_text,
        "points_cost": cost,
        "is_simulated": asset.is_simulated,
    }


@router.get("/media")
def list_media_assets(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(MuseMediaAsset)
        .filter(MuseMediaAsset.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseMediaAsset.created_at))
        .limit(50)
        .all()
    )
    return [
        {
            "id": a.id,
            "asset_type": a.asset_type,
            "provider": a.provider,
            "model": a.model,
            "prompt": a.prompt,
            "url": a.url,
            "thumbnail_url": a.thumbnail_url,
            "license_name": a.license_name,
            "attribution_text": a.attribution_text,
            "points_cost": a.points_cost,
            "is_simulated": a.is_simulated,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


# ---------------------------------------------------------------------------
# 5. Campaigns
# ---------------------------------------------------------------------------

class CampaignCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    description: str = ""
    channel: str = "linkedin"
    language: str = "en"
    post_count: int = Field(default=3, ge=1, le=10)
    grounding_text: str = ""
    grounding_urls: list[str] = Field(default_factory=list)
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None


class CampaignScheduleRequest(BaseModel):
    start_date: datetime
    cadence_days: int = Field(default=2, ge=1, le=14)


@router.get("/campaigns")
def list_campaigns(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(Campaign).filter(Campaign.workspace_id == ctx.workspace.id).order_by(desc(Campaign.created_at)).all()
    out = []
    for c in rows:
        items = db.query(ContentItem).filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.campaign_id == c.id).all()
        out.append(
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "channel": c.channel,
                "language": c.language,
                "status": c.status,
                "post_count": len(items),
                "tracking_code": c.tracking_code,
                "created_at": c.created_at.isoformat(),
            }
        )
    return out


@router.post("/campaigns", status_code=status.HTTP_201_CREATED)
def create_campaign(
    body: CampaignCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    grounding_chunks: list[str] = []
    if body.grounding_text.strip():
        grounding_chunks.append(body.grounding_text.strip()[:3000])
    for raw_url in body.grounding_urls[:3]:
        u = raw_url.strip()
        if not u:
            continue
        try:
            final_url, code, html = safe_fetch_html(u)
            page = extract_page(final_url, code, html, max_text_chars=2500)
            grounding_chunks.append(f"Source ({final_url}): {page.title} — {page.text}")
        except SafeFetchError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Grounding URL blocked/failed: {exc}")

    combined_grounding = "\n\n".join(grounding_chunks)
    brand_ctx = brand_context_provider.resolve(
        db, workspace_id=ctx.workspace.id, language=body.language, sub_brand_id=body.sub_brand_id, voice_profile_id=body.voice_profile_id
    )
    campaign = Campaign(
        workspace_id=ctx.workspace.id,
        name=body.name.strip(),
        description=body.description,
        channel=body.channel,
        language=body.language,
        post_count=body.post_count,
        grounding_text=combined_grounding[:6000],
        grounding_urls=body.grounding_urls[:3],
        sub_brand_id=brand_ctx.sub_brand_id,
        voice_profile_id=brand_ctx.voice_profile_id,
        status="active",
        tracking_code=f"mc-{uuid4().hex[:8]}",
    )
    db.add(campaign)
    db.flush()

    created_items: list[dict[str, Any]] = []
    for idx in range(1, body.post_count + 1):
        brief = f"{body.name.strip()} — {body.description or 'Core value'} (Post {idx} of {body.post_count})"
        draft = generate_content_draft(
            db,
            workspace_id=ctx.workspace.id,
            brief=brief,
            content_type="post",
            language=body.language,
            platform=body.channel,
            voice=brand_ctx.tone,
            persona=brand_ctx.persona,
            target_audience=brand_ctx.target_audience,
            guidelines=brand_ctx.guidelines,
            words_to_use=brand_ctx.preferred_phrases,
            words_to_avoid=brand_ctx.forbidden_phrases,
            grounding_text=combined_grounding,
            feature="campaign",
        )
        title = f"{body.name.strip()} #{idx}"
        item = ContentItem(
            workspace_id=ctx.workspace.id,
            campaign_id=campaign.id,
            sub_brand_id=brand_ctx.sub_brand_id,
            voice_profile_id=brand_ctx.voice_profile_id,
            voice_profile_version=brand_ctx.voice_version,
            title=title,
            content_type="post",
            language=body.language,
            platform=body.channel,
            body=draft["body"],
            variants=draft["variants"],
            brand_check_score=draft["brand_check_score"],
            forbidden_violations=draft["forbidden_violations"],
            brief_source="campaign",
            category="campaign",
            grounding_source="campaign_grounding" if combined_grounding else None,
            status="draft",
            content_hash=compute_content_hash({"title": title, "body": draft["body"], "platform": body.channel}),
            history=[{"version": 1, "body": draft["body"], "at": datetime.now(timezone.utc).isoformat()}],
            is_simulated=draft["is_simulated"],
        )
        db.add(item)
        db.flush()
        created_items.append(_serialize_content(item))

    return {"id": campaign.id, "name": campaign.name, "tracking_code": campaign.tracking_code, "items": created_items}


@router.get("/campaigns/{campaign_id}")
def get_campaign_detail(
    campaign_id: str,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    c = db.query(Campaign).filter(Campaign.workspace_id == ctx.workspace.id, Campaign.id == campaign_id).first()
    if not c:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    items = (
        db.query(ContentItem)
        .filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.campaign_id == c.id)
        .order_by(ContentItem.created_at.asc())
        .all()
    )
    return {
        "id": c.id,
        "name": c.name,
        "description": c.description,
        "channel": c.channel,
        "language": c.language,
        "status": c.status,
        "tracking_code": c.tracking_code,
        "grounding_urls": c.grounding_urls,
        "items": [_serialize_content(i) for i in items],
    }


@router.post("/campaigns/{campaign_id}/schedule")
def schedule_campaign_cadence(
    campaign_id: str,
    body: CampaignScheduleRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    items = (
        db.query(ContentItem)
        .filter(
            ContentItem.workspace_id == ctx.workspace.id,
            ContentItem.campaign_id == campaign_id,
            ContentItem.status == "approved",
        )
        .order_by(ContentItem.created_at.asc())
        .all()
    )
    if not items:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No approved posts in this campaign. Approve posts in Sentinel before scheduling.",
        )
    scheduled_ids = []
    for idx, item in enumerate(items):
        slot = body.start_date + timedelta(days=idx * body.cadence_days)
        item.scheduled_for = slot
        item.status = "scheduled"
        db.add(CalendarEntry(workspace_id=ctx.workspace.id, content_item_id=item.id, scheduled_date=slot, channel=item.platform))
        scheduled_ids.append(item.id)
    db.flush()
    return {"scheduled_count": len(scheduled_ids), "content_item_ids": scheduled_ids}


# ---------------------------------------------------------------------------
# 6. Autopilot
# ---------------------------------------------------------------------------

class AutopilotCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    channel: str = "linkedin"
    language: str = "en"
    theme: str = Field(min_length=3, max_length=1000)
    daily_post_count: int = Field(default=1, ge=1, le=25)
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None


class AutopilotUpdateRequest(BaseModel):
    is_enabled: bool | None = None
    daily_post_count: int | None = Field(default=None, ge=1, le=25)
    theme: str | None = None


@router.get("/autopilot")
def list_autopilot_configs(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plan = get_plan_limits(ctx.workspace.credit_plan)
    configs = (
        db.query(MuseAutopilotConfig)
        .filter(MuseAutopilotConfig.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseAutopilotConfig.created_at))
        .all()
    )
    return {
        "plan_daily_cap": plan.daily_autopilot_posts,
        "configs": [
            {
                "id": c.id,
                "name": c.name,
                "channel": c.channel,
                "language": c.language,
                "theme": c.theme,
                "daily_post_count": c.daily_post_count,
                "is_enabled": c.is_enabled,
                "last_run_date": c.last_run_date,
                "last_run_at": c.last_run_at.isoformat() if c.last_run_at else None,
                "last_error": c.last_error,
            }
            for c in configs
        ],
    }


@router.post("/autopilot", status_code=status.HTTP_201_CREATED)
def create_autopilot_config(
    body: AutopilotCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plan = get_plan_limits(ctx.workspace.credit_plan)
    capped = min(body.daily_post_count, plan.daily_autopilot_posts)
    cfg = MuseAutopilotConfig(
        workspace_id=ctx.workspace.id,
        name=body.name.strip(),
        channel=body.channel,
        language=body.language,
        theme=body.theme.strip(),
        daily_post_count=capped,
        sub_brand_id=body.sub_brand_id,
        voice_profile_id=body.voice_profile_id,
        is_enabled=True,
    )
    db.add(cfg)
    db.flush()
    return {"id": cfg.id, "name": cfg.name, "daily_post_count": cfg.daily_post_count, "plan_daily_cap": plan.daily_autopilot_posts, "is_enabled": cfg.is_enabled}


@router.patch("/autopilot/{config_id}")
def update_autopilot_config(
    config_id: str,
    body: AutopilotUpdateRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = db.query(MuseAutopilotConfig).filter(MuseAutopilotConfig.workspace_id == ctx.workspace.id, MuseAutopilotConfig.id == config_id).first()
    if not cfg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Autopilot config not found")
    if body.is_enabled is not None:
        cfg.is_enabled = body.is_enabled
    if body.daily_post_count is not None:
        plan = get_plan_limits(ctx.workspace.credit_plan)
        cfg.daily_post_count = min(body.daily_post_count, plan.daily_autopilot_posts)
    if body.theme is not None:
        cfg.theme = body.theme.strip()
    db.flush()
    return {"id": cfg.id, "is_enabled": cfg.is_enabled, "daily_post_count": cfg.daily_post_count}


@router.delete("/autopilot/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_autopilot_config(
    config_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> None:
    cfg = db.query(MuseAutopilotConfig).filter(MuseAutopilotConfig.workspace_id == ctx.workspace.id, MuseAutopilotConfig.id == config_id).first()
    if not cfg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Autopilot config not found")
    db.delete(cfg)
    db.flush()


@router.post("/autopilot/{config_id}/run-now")
def run_autopilot_now(
    config_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cfg = db.query(MuseAutopilotConfig).filter(MuseAutopilotConfig.workspace_id == ctx.workspace.id, MuseAutopilotConfig.id == config_id).first()
    if not cfg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Autopilot config not found")
    return run_autopilot_config(
        db,
        workspace=ctx.workspace,
        config=cfg,
        force_manual_key=f"autopilot-manual:{cfg.id}:{uuid4().hex[:8]}",
    )


# ---------------------------------------------------------------------------
# 7. Calendar, Timezone, Lifecycle Actions & Comments
# ---------------------------------------------------------------------------

class TimezoneRequest(BaseModel):
    timezone: str = Field(min_length=2, max_length=64)


class ScheduleItemRequest(BaseModel):
    scheduled_for: datetime


class CommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


@router.patch("/workspace/timezone")
def update_workspace_timezone(
    body: TimezoneRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        ZoneInfo(body.timezone)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid IANA timezone '{body.timezone}'")
    ctx.workspace.timezone = body.timezone
    db.flush()
    return {"timezone": ctx.workspace.timezone}


@router.get("/calendar")
def get_calendar_view(
    month: str | None = Query(default=None, description="YYYY-MM"),
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    tz_name = ctx.workspace.timezone or "Asia/Kolkata"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")
        tz_name = "Asia/Kolkata"

    now_local = datetime.now(tz)
    target_month = month or now_local.strftime("%Y-%m")
    items = (
        db.query(ContentItem)
        .filter(
            ContentItem.workspace_id == ctx.workspace.id,
            (ContentItem.scheduled_for.is_not(None)) | (ContentItem.published_at.is_not(None)),
        )
        .all()
    )
    events = []
    for item in items:
        dt = item.published_at or item.scheduled_for
        if not dt:
            continue
        local_dt = dt.astimezone(tz)
        if local_dt.strftime("%Y-%m") != target_month:
            continue
        events.append(
            {
                "id": item.id,
                "title": item.title,
                "platform": item.platform,
                "status": item.status,
                "local_date": local_dt.strftime("%Y-%m-%d"),
                "local_time": local_dt.strftime("%H:%M"),
                "is_simulated": item.is_simulated,
            }
        )
    events.sort(key=lambda e: (e["local_date"], e["local_time"]))
    return {"timezone": tz_name, "month": target_month, "events": events}


@router.post("/items/{item_id}/schedule")
def schedule_content_item(
    item_id: str,
    body: ScheduleItemRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = db.query(ContentItem).filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")
    if item.status not in ("approved", "scheduled", "failed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Item must be approved in Sentinel before scheduling (current status: '{item.status}').",
        )
    item.scheduled_for = body.scheduled_for
    item.status = "scheduled"
    item.failure_reason = None
    item.history = [*(item.history or []), {"version": item.version, "event": "scheduled", "at": body.scheduled_for.isoformat()}]
    db.add(CalendarEntry(workspace_id=ctx.workspace.id, content_item_id=item.id, scheduled_date=body.scheduled_for, channel=item.platform))
    db.flush()
    return _serialize_content(item)


@router.post("/items/{item_id}/cancel")
def cancel_content_item(
    item_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = db.query(ContentItem).filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")
    if item.status == "published":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Published items cannot be cancelled.")
    item.status = "cancelled"
    item.cancelled_at = datetime.now(timezone.utc)
    item.history = [*(item.history or []), {"version": item.version, "event": "cancelled", "at": item.cancelled_at.isoformat()}]
    db.flush()
    return _serialize_content(item)


@router.post("/items/{item_id}/retry")
def retry_failed_content_item(
    item_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = db.query(ContentItem).filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")
    if item.status != "failed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only failed items can be retried.")
    item.status = "scheduled"
    item.scheduled_for = datetime.now(timezone.utc)
    item.failure_reason = None
    job, _ = enqueue_job(
        db,
        workspace_id=ctx.workspace.id,
        job_type="publish_content",
        queue_name="publishing",
        payload={"content_item_id": item.id},
        idempotency_key=f"retry-pub-{item.id}-{uuid4().hex[:6]}",
    )
    return {"item": _serialize_content(item), "job_id": job.id}


@router.get("/items/{item_id}/comments")
def list_content_comments(
    item_id: str,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(MuseContentComment)
        .filter(MuseContentComment.workspace_id == ctx.workspace.id, MuseContentComment.content_item_id == item_id)
        .order_by(MuseContentComment.created_at.asc())
        .all()
    )
    return [{"id": r.id, "author_name": r.author_name, "body": r.body, "created_at": r.created_at.isoformat()} for r in rows]


@router.post("/items/{item_id}/comments", status_code=status.HTTP_201_CREATED)
def add_content_comment(
    item_id: str,
    body: CommentCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = db.query(ContentItem).filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")
    c = MuseContentComment(
        workspace_id=ctx.workspace.id,
        content_item_id=item.id,
        author_id=ctx.user.id,
        author_name=ctx.user.full_name,
        body=body.body.strip(),
    )
    db.add(c)
    db.flush()
    return {"id": c.id, "author_name": c.author_name, "body": c.body, "created_at": c.created_at.isoformat()}


# ---------------------------------------------------------------------------
# 8. Social Connections & OAuth (LinkedIn + X)
# ---------------------------------------------------------------------------

class OAuthStartRequest(BaseModel):
    platform: str = Field(pattern="^(linkedin|x)$")
    account_type: str = Field(default="personal", pattern="^(personal|organization)$")


class OAuthCallbackRequest(BaseModel):
    state: str
    code: str


class DemoConnectRequest(BaseModel):
    platform: str = Field(pattern="^(linkedin|x)$")
    account_type: str = Field(default="personal", pattern="^(personal|organization)$")
    account_name: str = Field(min_length=2, max_length=120)


@router.get("/connections/platforms")
def list_connection_platforms(
    _ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
) -> list[dict[str, Any]]:
    return get_platform_config_status()


@router.get("/connections")
def list_connections(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(SocialConnection)
        .filter(SocialConnection.workspace_id == ctx.workspace.id)
        .order_by(desc(SocialConnection.created_at))
        .all()
    )
    return [
        {
            "id": r.id,
            "platform": r.platform,
            "account_type": r.account_type,
            "account_id": r.account_id,
            "account_name": r.account_name,
            "scopes": r.scopes,
            "status": r.status,
            "last_error": r.last_error,
            "token_key_id": r.token_key_id,
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
            "is_simulated": r.is_simulated,
        }
        for r in rows
    ]


@router.post("/connections/oauth/start")
def start_social_oauth(
    body: OAuthStartRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_state = secrets.token_urlsafe(24)
    state_hash = hashlib.sha256(raw_state.encode("utf-8")).hexdigest()
    verifier, challenge = generate_pkce_pair() if body.platform == "x" else (None, None)
    try:
        auth_url, scopes, redirect_uri = build_oauth_authorize_url(
            platform=body.platform,
            state=raw_state,
            account_type=body.account_type,
            code_challenge=challenge,
        )
    except SocialPublishError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    enc_verifier = encrypt_token(verifier, aad=ctx.workspace.id)[0] if verifier else None
    db.add(
        OAuthState(
            workspace_id=ctx.workspace.id,
            user_id=ctx.user.id,
            platform=body.platform,
            account_type=body.account_type,
            state_hash=state_hash,
            code_verifier_encrypted=enc_verifier,
            redirect_uri=redirect_uri,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
    )
    db.flush()
    return {"authorize_url": auth_url, "platform": body.platform, "scopes": scopes}


@router.post("/connections/oauth/callback")
def complete_social_oauth(
    body: OAuthCallbackRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    state_hash = hashlib.sha256(body.state.encode("utf-8")).hexdigest()
    oauth_state = (
        db.query(OAuthState)
        .filter(OAuthState.workspace_id == ctx.workspace.id, OAuthState.state_hash == state_hash)
        .first()
    )
    now = datetime.now(timezone.utc)
    if not oauth_state or oauth_state.used_at is not None or oauth_state.expires_at < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OAuth state is invalid or expired.")

    verifier = decrypt_token(oauth_state.code_verifier_encrypted, aad=ctx.workspace.id) if oauth_state.code_verifier_encrypted else None
    try:
        tok = exchange_oauth_code(
            platform=oauth_state.platform,
            code=body.code,
            redirect_uri=oauth_state.redirect_uri,
            code_verifier=verifier,
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"OAuth token exchange failed: {exc}")

    enc_access, key_id = encrypt_token(tok["access_token"], aad=ctx.workspace.id)
    enc_ref = encrypt_token(tok["refresh_token"], aad=ctx.workspace.id)[0] if tok.get("refresh_token") else None
    conn = SocialConnection(
        workspace_id=ctx.workspace.id,
        platform=oauth_state.platform,
        account_type=oauth_state.account_type,
        account_id=str(tok["account_id"]),
        account_name=str(tok["account_name"]),
        scopes=tok["scopes"],
        access_token_encrypted=enc_access,
        refresh_token_encrypted=enc_ref,
        token_key_id=key_id,
        expires_at=now + timedelta(seconds=int(tok.get("expires_in", 3600))),
        status="connected",
        is_simulated=False,
    )
    oauth_state.used_at = now
    db.add(conn)
    db.flush()
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="social.connected",
        resource_type="social_connection",
        resource_id=conn.id,
        details={"platform": conn.platform, "account_type": conn.account_type},
    )
    return {"id": conn.id, "platform": conn.platform, "account_name": conn.account_name, "status": conn.status, "is_simulated": False}


@router.post("/connections/demo-connect", status_code=status.HTTP_201_CREATED)
def demo_connect_account(
    body: DemoConnectRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not settings.DEMO_MODE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Simulated social connections are disabled outside DEMO_MODE.")
    plan = get_plan_limits(ctx.workspace.credit_plan)
    existing_count = db.query(SocialConnection).filter(SocialConnection.workspace_id == ctx.workspace.id).count()
    if existing_count >= plan.max_social_accounts:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=f"Plan limit reached ({plan.max_social_accounts} accounts).")

    enc_access, key_id = encrypt_token(f"sim-token-{uuid4().hex}", aad=ctx.workspace.id)
    conn = SocialConnection(
        workspace_id=ctx.workspace.id,
        platform=body.platform,
        account_type=body.account_type,
        account_id=f"demo-{uuid4().hex[:8]}",
        account_name=body.account_name.strip(),
        scopes=["simulated"],
        access_token_encrypted=enc_access,
        token_key_id=key_id,
        status="connected",
        is_simulated=True,
    )
    db.add(conn)
    db.flush()
    return {"id": conn.id, "platform": conn.platform, "account_name": conn.account_name, "status": conn.status, "is_simulated": True}


@router.delete("/connections/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_social_account(
    connection_id: str,
    ctx: WorkspaceContext = Depends(require_permission("workspace:write")),
    db: Session = Depends(get_db),
) -> None:
    conn = (
        db.query(SocialConnection)
        .filter(SocialConnection.workspace_id == ctx.workspace.id, SocialConnection.id == connection_id)
        .first()
    )
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found")
    db.delete(conn)
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="social.disconnected",
        resource_type="social_connection",
        resource_id=connection_id,
        details={"platform": conn.platform},
    )
    db.flush()
