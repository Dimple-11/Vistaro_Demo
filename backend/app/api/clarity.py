from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.muse_agent import generate_content_draft
from app.agents.clarity_agent import audit_brand_content, suggest_buyer_questions
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.gateway.tools import compute_content_hash, record_audit
from app.integrations.visibility import CONSUMER_DISCLAIMER, run_visibility_platform
from app.models.core_engine import BrandAudit, BrandMention, BrandProfile, ContentItem, VisibilityPrompt, VisibilityRun

router = APIRouter(tags=["Clarity"])


class BrandProfileRequest(BaseModel):
    mission: str = ""
    audience: str = ""
    voice: str = "Warm, clear, encouraging"
    words_to_use: list[str] = Field(default_factory=list)
    words_to_avoid: list[str] = Field(default_factory=list)
    colors: list[str] = Field(default_factory=list)
    fonts: list[str] = Field(default_factory=list)
    logo_url: str | None = None
    approve: bool = False


class BrandAuditRequest(BaseModel):
    source_type: str = Field(pattern="^(text|url|image)$", default="text")
    source_input: str = Field(min_length=3, max_length=5000)


class VisibilityPromptRequest(BaseModel):
    question: str = Field(min_length=5, max_length=500)
    category: str = "discovery"


class RunVisibilityRequest(BaseModel):
    prompt_id: str
    platforms: list[str] = Field(default_factory=lambda: ["chatgpt", "gemini", "perplexity", "google_ai_overviews"])
    sample_size: int = Field(default=3, ge=1, le=5)
    competitors: list[str] = Field(default_factory=list)


class FixGapRequest(BaseModel):
    prompt_question: str
    platform: str
    language: str = "en"


@router.get("/clarity/brand-profile")
@router.get("/lens/brand-profile", include_in_schema=False)
def get_brand_profile(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any] | None:
    profile = (
        db.query(BrandProfile)
        .filter(BrandProfile.workspace_id == ctx.workspace.id)
        .order_by(desc(BrandProfile.version))
        .first()
    )
    if not profile:
        return None
    return {
        "id": profile.id,
        "version": profile.version,
        "is_approved": profile.is_approved,
        "mission": profile.mission,
        "audience": profile.audience,
        "voice": profile.voice,
        "words_to_use": profile.words_to_use,
        "words_to_avoid": profile.words_to_avoid,
        "colors": profile.colors,
        "fonts": profile.fonts,
        "logo_url": profile.logo_url,
        "updated_at": profile.updated_at.isoformat(),
    }


@router.post("/clarity/brand-profile", status_code=status.HTTP_201_CREATED)
@router.post("/lens/brand-profile", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def save_brand_profile(
    body: BrandProfileRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    latest = (
        db.query(BrandProfile)
        .filter(BrandProfile.workspace_id == ctx.workspace.id)
        .order_by(desc(BrandProfile.version))
        .first()
    )
    next_version = (latest.version + 1) if latest else 1
    profile = BrandProfile(
        workspace_id=ctx.workspace.id,
        version=next_version,
        is_approved=body.approve,
        approved_by=ctx.user.id if body.approve else None,
        mission=body.mission,
        audience=body.audience,
        voice=body.voice,
        words_to_use=body.words_to_use,
        words_to_avoid=body.words_to_avoid,
        colors=body.colors,
        fonts=body.fonts,
        logo_url=body.logo_url,
    )
    db.add(profile)
    db.flush()
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="brand_profile.saved",
        resource_type="brand_profile",
        resource_id=profile.id,
        details={"version": next_version, "approved": body.approve},
    )
    return {"id": profile.id, "version": profile.version, "is_approved": profile.is_approved}


@router.post("/clarity/audit", status_code=status.HTTP_201_CREATED)
@router.post("/lens/audit", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def run_brand_audit(
    body: BrandAuditRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = (
        db.query(BrandProfile)
        .filter(BrandProfile.workspace_id == ctx.workspace.id)
        .order_by(desc(BrandProfile.is_approved), desc(BrandProfile.version))
        .first()
    )
    result = audit_brand_content(
        db,
        workspace_id=ctx.workspace.id,
        source_type=body.source_type,
        source_input=body.source_input,
        voice=profile.voice if profile else "",
        words_to_use=profile.words_to_use if profile else [],
        words_to_avoid=profile.words_to_avoid if profile else [],
        colors=profile.colors if profile else [],
    )
    audit = BrandAudit(
        workspace_id=ctx.workspace.id,
        source_type=body.source_type,
        source_input=body.source_input,
        **result,
    )
    db.add(audit)
    db.flush()
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="agent",
        actor_id="Clarity Brand Audit",
        event_type="brand_audit.completed",
        resource_type="brand_audit",
        resource_id=audit.id,
        details={"overall_score": audit.overall_score, "source_type": body.source_type},
    )
    return {
        "id": audit.id,
        "source_type": audit.source_type,
        **result,
        "created_at": audit.created_at.isoformat(),
    }


@router.get("/clarity/audits")
@router.get("/lens/audits", include_in_schema=False)
def list_audits(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(BrandAudit)
        .filter(BrandAudit.workspace_id == ctx.workspace.id)
        .order_by(desc(BrandAudit.created_at))
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "source_type": r.source_type,
            "overall_score": r.overall_score,
            "messaging_score": r.messaging_score,
            "voice_score": r.voice_score,
            "visual_score": r.visual_score,
            "reasons": r.reasons,
            "fixes": r.fixes,
            "is_simulated": r.is_simulated,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/clarity/visibility/prompts")
@router.get("/lens/visibility/prompts", include_in_schema=False)
def list_visibility_prompts(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(VisibilityPrompt)
        .filter(VisibilityPrompt.workspace_id == ctx.workspace.id)
        .order_by(desc(VisibilityPrompt.created_at))
        .all()
    )
    ob = ctx.workspace.onboarding_data or {}
    suggestions = suggest_buyer_questions(
        str(ob.get("business_type", "Online Educator")),
        str(ob.get("offerings", "Class 10 Science live classes")),
    )
    return {
        "disclaimer": CONSUMER_DISCLAIMER,
        "suggestions": suggestions,
        "prompts": [{"id": r.id, "question": r.question, "category": r.category} for r in rows],
    }


@router.post("/clarity/visibility/prompts", status_code=status.HTTP_201_CREATED)
@router.post("/lens/visibility/prompts", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def add_visibility_prompt(
    body: VisibilityPromptRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = VisibilityPrompt(workspace_id=ctx.workspace.id, question=body.question.strip(), category=body.category)
    db.add(p)
    db.flush()
    return {"id": p.id, "question": p.question, "category": p.category}


@router.post("/clarity/visibility/run", status_code=status.HTTP_201_CREATED)
@router.post("/lens/visibility/run", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def execute_visibility_run(
    body: RunVisibilityRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    prompt = (
        db.query(VisibilityPrompt)
        .filter(VisibilityPrompt.id == body.prompt_id, VisibilityPrompt.workspace_id == ctx.workspace.id)
        .first()
    )
    if not prompt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visibility prompt not found")

    reports: list[dict[str, Any]] = []
    for platform in body.platforms:
        samples = run_visibility_platform(
            platform=platform,
            question=prompt.question,
            brand_name=ctx.workspace.name,
            competitors=body.competitors,
            sample_size=body.sample_size,
        )
        mention_count = sum(1 for s in samples if s.mentioned)
        rate = round(mention_count / len(samples), 2)
        positions = [s.position for s in samples if s.position is not None]
        avg_pos = round(sum(positions) / len(positions), 2) if positions else None
        sentiment = "positive" if any(s.sentiment == "positive" for s in samples) else ("neutral" if mention_count > 0 else "not_mentioned")
        cited = list({src for s in samples for src in s.cited_sources})
        comps = list({c for s in samples for c in s.competitors_mentioned})

        run = VisibilityRun(
            workspace_id=ctx.workspace.id,
            prompt_id=prompt.id,
            platform=platform,
            sample_size=len(samples),
            mention_count=mention_count,
            mention_rate=rate,
            avg_position=avg_pos,
            sentiment=sentiment,
            cited_sources=cited,
            competitors_mentioned=comps,
            is_simulated=True,
        )
        db.add(run)
        db.flush()

        for s in samples:
            db.add(
                BrandMention(
                    workspace_id=ctx.workspace.id,
                    run_id=run.id,
                    platform=platform,
                    mentioned=s.mentioned,
                    position=s.position,
                    sentiment=s.sentiment,
                    excerpt=s.excerpt,
                )
            )
        reports.append(
            {
                "run_id": run.id,
                "platform": platform,
                "sample_size": run.sample_size,
                "mention_count": run.mention_count,
                "mention_rate": run.mention_rate,
                "avg_position": run.avg_position,
                "sentiment": run.sentiment,
                "cited_sources": run.cited_sources,
                "competitors_mentioned": run.competitors_mentioned,
                "is_simulated": run.is_simulated,
            }
        )

    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="agent",
        actor_id="AI Visibility Agent",
        event_type="visibility.run_completed",
        resource_type="visibility_prompt",
        resource_id=prompt.id,
        details={"platforms": body.platforms, "sample_size": body.sample_size},
    )
    return {"prompt": prompt.question, "disclaimer": CONSUMER_DISCLAIMER, "reports": reports}


@router.get("/clarity/visibility/runs")
@router.get("/lens/visibility/runs", include_in_schema=False)
def list_visibility_runs(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(VisibilityRun, VisibilityPrompt)
        .join(VisibilityPrompt, VisibilityPrompt.id == VisibilityRun.prompt_id)
        .filter(VisibilityRun.workspace_id == ctx.workspace.id)
        .order_by(desc(VisibilityRun.created_at))
        .limit(40)
        .all()
    )
    return {
        "disclaimer": CONSUMER_DISCLAIMER,
        "runs": [
            {
                "run_id": r.id,
                "prompt_question": p.question,
                "platform": r.platform,
                "sample_size": r.sample_size,
                "mention_count": r.mention_count,
                "mention_rate": r.mention_rate,
                "avg_position": r.avg_position,
                "sentiment": r.sentiment,
                "competitors_mentioned": r.competitors_mentioned,
                "cited_sources": r.cited_sources,
                "is_simulated": r.is_simulated,
                "created_at": r.created_at.isoformat(),
            }
            for r, p in rows
        ],
    }


@router.post("/clarity/visibility/fix-gap", status_code=status.HTTP_201_CREATED)
@router.post("/lens/visibility/fix-gap", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def fix_visibility_gap(
    body: FixGapRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """One-click sends an AI visibility gap brief to Muse as a draft for approval."""
    profile = (
        db.query(BrandProfile)
        .filter(BrandProfile.workspace_id == ctx.workspace.id)
        .order_by(desc(BrandProfile.is_approved), desc(BrandProfile.version))
        .first()
    )
    draft = generate_content_draft(
        db,
        workspace_id=ctx.workspace.id,
        brief=f"Answer buyer question: {body.prompt_question}",
        content_type="post",
        language=body.language,
        platform=body.platform,
        voice=profile.voice if profile else "",
        words_to_use=profile.words_to_use if profile else [],
        words_to_avoid=profile.words_to_avoid if profile else [],
    )
    item = ContentItem(
        workspace_id=ctx.workspace.id,
        title=f"AI Gap Fix: {body.prompt_question[:70]}",
        content_type="post",
        language=body.language,
        platform=body.platform,
        body=draft["body"],
        variants=draft["variants"],
        brand_check_score=draft["brand_check_score"],
        brief_source="ai_visibility_gap",
        status="draft",
        content_hash=compute_content_hash({"body": draft["body"]}),
        history=[{"version": 1, "body": draft["body"], "at": datetime.now(timezone.utc).isoformat()}],
        is_simulated=draft["is_simulated"],
    )
    db.add(item)
    db.flush()
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="agent",
        actor_id="AI Visibility Agent",
        event_type="visibility.gap_sent_to_muse",
        resource_type="content_item",
        resource_id=item.id,
        details={"platform": body.platform},
    )
    return {"content_item_id": item.id, "title": item.title, "status": item.status, "note": CONSUMER_DISCLAIMER}
