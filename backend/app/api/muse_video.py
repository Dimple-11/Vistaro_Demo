"""Phase 3 Muse Video API: Attention Wizard (5 approval-gated stages),
Clone a Reel (format/beats only), AI Video clips (fal.ai Wan/Kling), and HMAC-verified webhooks.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_permission
from app.core.config import settings
from app.core.database import AdminSessionLocal, get_db
from app.core.plans import get_points_cost
from app.gateway.tools import compute_content_hash, record_audit
from app.integrations.video_engine import (
    FAL_VIDEO_MODELS,
    generate_engine_audio,
    generate_reel_script,
    get_engine_health,
    poll_fal_video_clip,
    render_engine_reel,
    submit_fal_video_clip,
    verify_webhook_signature,
)
from app.models.core_engine import ContentItem
from app.models.muse_video import MuseAiVideoClip, MuseVideoProject, MuseWebhookEvent
from app.services.brand_context import brand_context_provider
from app.services.events import emit_event
from app.services.points import commit_hold, hold_points, refund_hold

router = APIRouter(prefix="/muse/video", tags=["Muse Video"])


def _serialize_project(p: MuseVideoProject) -> dict[str, Any]:
    return {
        "id": p.id,
        "title": p.title,
        "topic": p.topic,
        "source_url": p.source_url,
        "format_type": p.format_type,
        "language": p.language,
        "blueprint_source": p.blueprint_source,
        "blueprint_id": p.blueprint_id,
        "current_stage": p.current_stage,
        "stage_status": p.stage_status or {},
        "revision": p.revision,
        "beats": p.beats or [],
        "caption": p.caption,
        "hashtags": p.hashtags or [],
        "audio_job_id": p.audio_job_id,
        "audio_url": p.audio_url,
        "audio_duration_seconds": p.audio_duration_seconds,
        "word_timings_count": len(p.word_timings or []),
        "render_job_id": p.render_job_id,
        "render_url": p.render_url,
        "render_status": p.render_status,
        "render_error": p.render_error,
        "content_item_id": p.content_item_id,
        "engine_mode": p.engine_mode,
        "is_simulated": p.is_simulated,
        "updated_at": p.updated_at.isoformat(),
    }


def _serialize_clip(c: MuseAiVideoClip) -> dict[str, Any]:
    return {
        "id": c.id,
        "prompt": c.prompt,
        "provider": c.provider,
        "model_key": c.model_key,
        "model_endpoint": c.model_endpoint,
        "duration_seconds": c.duration_seconds,
        "status": c.status,
        "provider_job_id": c.provider_job_id,
        "video_url": c.video_url,
        "points_cost": c.points_cost,
        "error_message": c.error_message,
        "is_simulated": c.is_simulated,
        "created_at": c.created_at.isoformat(),
    }


def _get_project(db: Session, workspace_id: str, project_id: str) -> MuseVideoProject:
    p = (
        db.query(MuseVideoProject)
        .filter(MuseVideoProject.workspace_id == workspace_id, MuseVideoProject.id == project_id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found")
    return p


@router.get("/engine/health")
def video_engine_health(_ctx: WorkspaceContext = Depends(require_permission("workspace:read"))) -> dict[str, Any]:
    return get_engine_health()


# ---------------------------------------------------------------------------
# Attention Wizard & Clone a Reel
# ---------------------------------------------------------------------------

class CreateVideoProjectRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    topic: str = Field(min_length=3, max_length=2000)
    source_url: str | None = None
    format_type: str = Field(default="short", pattern="^(short|long)$")
    language: str = Field(default="en", pattern="^(en|hi|hinglish)$")
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None


class CloneReelRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    topic: str = Field(min_length=3, max_length=2000)
    blueprint_id: str = Field(min_length=2, max_length=128)
    blueprint_beats: list[dict[str, Any]] = Field(min_length=1, max_length=10)
    language: str = Field(default="en", pattern="^(en|hi|hinglish)$")
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None


class UpdateScriptRequest(BaseModel):
    beats: list[dict[str, Any]]
    caption: str | None = None
    hashtags: list[str] | None = None


class UpdateSceneRequest(BaseModel):
    beats: list[dict[str, Any]]


class TriggerStageRequest(BaseModel):
    simulate_failure: bool = False


@router.get("/projects")
def list_video_projects(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(MuseVideoProject)
        .filter(MuseVideoProject.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseVideoProject.updated_at))
        .all()
    )
    return [_serialize_project(p) for p in rows]


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_video_project(
    body: CreateVideoProjectRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    brand_ctx = brand_context_provider.resolve(
        db, workspace_id=ctx.workspace.id, language=body.language, sub_brand_id=body.sub_brand_id, voice_profile_id=body.voice_profile_id
    )
    script = generate_reel_script(
        db,
        workspace_id=ctx.workspace.id,
        topic=body.topic,
        format_type=body.format_type,
        language=body.language,
        voice=brand_ctx.tone,
        words_to_avoid=brand_ctx.forbidden_phrases,
    )
    p = MuseVideoProject(
        workspace_id=ctx.workspace.id,
        title=body.title.strip(),
        topic=body.topic.strip(),
        source_url=body.source_url,
        format_type=body.format_type,
        language=body.language,
        sub_brand_id=brand_ctx.sub_brand_id,
        voice_profile_id=brand_ctx.voice_profile_id,
        voice_profile_version=brand_ctx.voice_version,
        current_stage="script",
        stage_status={"script": "in_review", "audio": "pending", "scene": "pending", "reel": "pending", "distribution": "pending"},
        beats=script["beats"],
        caption=script["caption"],
        hashtags=script["hashtags"],
        engine_mode=settings.MUSE_VIDEO_ENGINE_MODE,
        is_simulated=script["is_simulated"],
    )
    db.add(p)
    db.flush()
    return _serialize_project(p)


@router.post("/clone-reel", status_code=status.HTTP_201_CREATED)
def clone_reel_from_blueprint(
    body: CloneReelRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Reuse ONLY format & beat structure from a Clarity/Lens blueprint; rewrite narration freshly."""
    brand_ctx = brand_context_provider.resolve(
        db, workspace_id=ctx.workspace.id, language=body.language, sub_brand_id=body.sub_brand_id, voice_profile_id=body.voice_profile_id
    )
    script = generate_reel_script(
        db,
        workspace_id=ctx.workspace.id,
        topic=body.topic,
        format_type="short",
        language=body.language,
        voice=brand_ctx.tone,
        words_to_avoid=brand_ctx.forbidden_phrases,
        blueprint_beats=body.blueprint_beats,
    )
    p = MuseVideoProject(
        workspace_id=ctx.workspace.id,
        title=body.title.strip(),
        topic=body.topic.strip(),
        format_type="short",
        language=body.language,
        sub_brand_id=brand_ctx.sub_brand_id,
        voice_profile_id=brand_ctx.voice_profile_id,
        voice_profile_version=brand_ctx.voice_version,
        blueprint_source="clarity_blueprint",
        blueprint_id=body.blueprint_id,
        current_stage="script",
        stage_status={"script": "in_review", "audio": "pending", "scene": "pending", "reel": "pending", "distribution": "pending"},
        beats=script["beats"],
        caption=script["caption"],
        hashtags=script["hashtags"],
        engine_mode=settings.MUSE_VIDEO_ENGINE_MODE,
        is_simulated=script["is_simulated"],
    )
    db.add(p)
    db.flush()
    return _serialize_project(p)


@router.patch("/projects/{project_id}/script")
def edit_project_script(
    project_id: str,
    body: UpdateScriptRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    p.beats = body.beats
    if body.caption is not None:
        p.caption = body.caption
    if body.hashtags is not None:
        p.hashtags = body.hashtags
    p.revision += 1
    # Editing script invalidates downstream approvals
    p.current_stage = "script"
    p.stage_status = {"script": "in_review", "audio": "pending", "scene": "pending", "reel": "pending", "distribution": "pending"}
    db.flush()
    return _serialize_project(p)


@router.post("/projects/{project_id}/script/approve")
def approve_script_stage(
    project_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    st = dict(p.stage_status or {})
    st["script"] = "approved"
    p.stage_status = st
    p.current_stage = "audio"
    db.flush()
    return _serialize_project(p)


@router.post("/projects/{project_id}/audio/generate")
def generate_audio_stage(
    project_id: str,
    body: TriggerStageRequest | None = None,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    if (p.stage_status or {}).get("script") != "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approve the Script stage before generating audio.")

    cost = get_points_cost("attention_wizard_audio")
    hold = hold_points(
        db,
        workspace_id=ctx.workspace.id,
        amount=cost,
        description=f"Attention Wizard audio: {p.title[:50]}",
        reference_type="video_project_audio",
        reference_id=f"{p.id}:v{p.revision}",
    )
    try:
        res = generate_engine_audio(
            project_id=p.id,
            beats=p.beats,
            language=p.language,
            idempotency_key=f"audio:{p.id}:v{p.revision}",
            simulate_failure=bool(body and body.simulate_failure),
        )
        p.audio_job_id = res["job_id"]
        p.audio_url = res.get("audio_url")
        p.audio_duration_seconds = res.get("duration_seconds")
        p.word_timings = res.get("word_timings") or []
        p.audio_hold_id = hold.hold_id
        p.is_simulated = bool(res.get("is_simulated", True))
        st = dict(p.stage_status or {})
        st["audio"] = "in_review"
        p.stage_status = st
        commit_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id)
    except Exception as exc:
        refund_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id, reason="Audio generation failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Audio generation failed (Points refunded): {exc}")
    db.flush()
    return _serialize_project(p)


@router.post("/projects/{project_id}/audio/approve")
def approve_audio_stage(
    project_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    if not p.audio_url:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Generate audio before approving.")
    st = dict(p.stage_status or {})
    st["audio"] = "approved"
    p.stage_status = st
    p.current_stage = "scene"
    db.flush()
    return _serialize_project(p)


@router.patch("/projects/{project_id}/scene")
def update_scene_stage(
    project_id: str,
    body: UpdateSceneRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    p.beats = body.beats
    st = dict(p.stage_status or {})
    st["scene"] = "in_review"
    st["reel"] = "pending"
    st["distribution"] = "pending"
    p.stage_status = st
    p.current_stage = "scene"
    db.flush()
    return _serialize_project(p)


@router.post("/projects/{project_id}/scene/approve")
def approve_scene_stage(
    project_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    if (p.stage_status or {}).get("audio") != "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approve the Audio stage before approving scenes.")
    st = dict(p.stage_status or {})
    st["scene"] = "approved"
    p.stage_status = st
    p.current_stage = "reel"
    db.flush()
    return _serialize_project(p)


@router.post("/projects/{project_id}/reel/render")
def render_reel_stage(
    project_id: str,
    body: TriggerStageRequest | None = None,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    if (p.stage_status or {}).get("scene") != "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approve the Scene stage before rendering.")

    cost = get_points_cost("attention_wizard_render")
    hold = hold_points(
        db,
        workspace_id=ctx.workspace.id,
        amount=cost,
        description=f"Attention Wizard render: {p.title[:50]}",
        reference_type="video_project_render",
        reference_id=f"{p.id}:v{p.revision}:{uuid4().hex[:6]}",
    )
    try:
        res = render_engine_reel(
            project_id=p.id,
            format_type=p.format_type,
            audio_url=p.audio_url or "",
            word_timings=p.word_timings or [],
            beats=p.beats or [],
            idempotency_key=f"render:{p.id}:v{p.revision}:{uuid4().hex[:6]}",
            simulate_failure=bool(body and body.simulate_failure),
        )
        p.render_job_id = res["job_id"]
        p.render_url = res.get("render_url")
        p.render_status = res.get("status", "completed")
        p.render_hold_id = hold.hold_id
        p.render_error = None
        p.is_simulated = bool(res.get("is_simulated", True))
        if p.render_status == "completed":
            commit_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id)
            st = dict(p.stage_status or {})
            st["reel"] = "in_review"
            p.stage_status = st
            emit_event(
                db,
                workspace_id=ctx.workspace.id,
                event_type="video.render_completed",
                aggregate_type="muse_video_project",
                aggregate_id=p.id,
                payload={"render_url": p.render_url, "is_simulated": p.is_simulated},
                idempotency_key=f"video.render_completed:{p.id}:{p.render_job_id}",
            )
    except Exception as exc:
        p.render_status = "failed"
        p.render_error = str(exc)[:400]
        refund_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id, reason="Reel render failed")
        db.flush()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Reel render failed (Points refunded): {exc}")
    db.flush()
    return _serialize_project(p)


@router.post("/projects/{project_id}/reel/approve")
def approve_reel_stage(
    project_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    if p.render_status != "completed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Complete rendering before approving the reel.")
    st = dict(p.stage_status or {})
    st["reel"] = "approved"
    p.stage_status = st
    p.current_stage = "distribution"
    db.flush()
    return _serialize_project(p)


@router.post("/projects/{project_id}/distribute")
def distribute_reel_to_board(
    project_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = _get_project(db, ctx.workspace.id, project_id)
    if (p.stage_status or {}).get("reel") != "approved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Approve the rendered Reel before distributing.")

    body_text = f"{p.caption}\n\n{' '.join(p.hashtags or [])}\n\nReel Asset: {p.render_url}".strip()
    item = ContentItem(
        workspace_id=ctx.workspace.id,
        sub_brand_id=p.sub_brand_id,
        voice_profile_id=p.voice_profile_id,
        voice_profile_version=p.voice_profile_version,
        title=f"Reel: {p.title}",
        content_type="reel_script",
        language=p.language,
        platform="instagram",
        body=body_text,
        variants=[{"label": "Reel Distribution", "body": body_text}],
        brand_check_score=90,
        brief_source="attention_wizard",
        category="video_reel",
        status="draft",
        content_hash=compute_content_hash({"title": f"Reel: {p.title}", "body": body_text, "platform": "instagram"}),
        history=[{"version": 1, "event": "distributed_from_wizard", "at": datetime.now(timezone.utc).isoformat()}],
        is_simulated=p.is_simulated,
    )
    db.add(item)
    db.flush()
    p.content_item_id = item.id
    st = dict(p.stage_status or {})
    st["distribution"] = "approved"
    p.stage_status = st
    p.current_stage = "completed"
    emit_event(
        db,
        workspace_id=ctx.workspace.id,
        event_type="content.drafted",
        aggregate_type="content_item",
        aggregate_id=item.id,
        payload={"source": "attention_wizard", "project_id": p.id},
        idempotency_key=f"content.drafted:{item.id}",
    )
    db.flush()
    return {"project": _serialize_project(p), "content_item_id": item.id}


# ---------------------------------------------------------------------------
# AI Video Clips (fal.ai Wan / Kling — separate hosted service flow)
# ---------------------------------------------------------------------------

class CreateClipRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=1000)
    model_key: str = Field(default="wan", pattern="^(wan|kling)$")
    duration_seconds: int = Field(default=5, ge=5, le=10)
    simulate_failure: bool = False


@router.get("/clips")
def list_video_clips(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(MuseAiVideoClip)
        .filter(MuseAiVideoClip.workspace_id == ctx.workspace.id)
        .order_by(desc(MuseAiVideoClip.created_at))
        .all()
    )
    return {
        "models": [{"key": k, "label": v["label"], "points_5s": v["points_5s"], "points_10s": v["points_10s"]} for k, v in FAL_VIDEO_MODELS.items()],
        "configured": bool(settings.FAL_API_KEY),
        "clips": [_serialize_clip(c) for c in rows],
    }


@router.post("/clips", status_code=status.HTTP_201_CREATED)
def create_ai_video_clip(
    body: CreateClipRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    cost_action = "ai_video_clip_10s" if body.duration_seconds > 5 else "ai_video_clip_5s"
    cost = get_points_cost(cost_action)
    hold = hold_points(
        db,
        workspace_id=ctx.workspace.id,
        amount=cost,
        description=f"AI Video ({body.model_key}): {body.prompt[:50]}",
        reference_type="ai_video_clip",
        reference_id=str(uuid4()),
    )
    try:
        res = submit_fal_video_clip(
            prompt=body.prompt,
            model_key=body.model_key,
            duration_seconds=body.duration_seconds,
            simulate_failure=body.simulate_failure,
        )
        clip = MuseAiVideoClip(
            workspace_id=ctx.workspace.id,
            prompt=body.prompt.strip(),
            provider="fal",
            model_key=body.model_key,
            model_endpoint=res["model_endpoint"],
            duration_seconds=body.duration_seconds,
            status=res["status"],
            provider_job_id=res["provider_job_id"],
            video_url=res.get("video_url"),
            points_hold_id=hold.hold_id,
            points_cost=cost,
            is_simulated=bool(res.get("is_simulated", True)),
        )
        db.add(clip)
        if clip.status == "completed":
            commit_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id)
        db.flush()
        return _serialize_clip(clip)
    except Exception as exc:
        refund_hold(db, workspace_id=ctx.workspace.id, hold_id=hold.hold_id, reason="AI video clip failed")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI video failed (Points refunded): {exc}")


@router.post("/clips/{clip_id}/poll")
def poll_ai_video_clip(
    clip_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    clip = (
        db.query(MuseAiVideoClip)
        .filter(MuseAiVideoClip.workspace_id == ctx.workspace.id, MuseAiVideoClip.id == clip_id)
        .first()
    )
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found")
    if clip.status == "completed" or not clip.provider_job_id:
        return _serialize_clip(clip)
    res = poll_fal_video_clip(model_endpoint=clip.model_endpoint, provider_job_id=clip.provider_job_id)
    clip.status = res["status"]
    if res.get("video_url"):
        clip.video_url = res["video_url"]
        if clip.points_hold_id:
            commit_hold(db, workspace_id=ctx.workspace.id, hold_id=clip.points_hold_id)
    db.flush()
    return _serialize_clip(clip)


# ---------------------------------------------------------------------------
# Signed Webhooks (Engine & fal.ai — HMAC verified + replay protected + idempotent)
# ---------------------------------------------------------------------------

@router.post("/webhooks/engine")
async def engine_webhook(
    request: Request,
    x_muse_timestamp: str | None = Header(default=None),
    x_muse_signature: str | None = Header(default=None),
    x_muse_event_id: str | None = Header(default=None),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_webhook_signature(
        secret=settings.MUSE_VIDEO_ENGINE_WEBHOOK_SECRET,
        timestamp=x_muse_timestamp,
        signature=x_muse_signature,
        raw_body=raw_body,
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

    payload = await request.json()
    event_id = x_muse_event_id or payload.get("event_id") or str(uuid4())
    with AdminSessionLocal() as db:
        if db.query(MuseWebhookEvent).filter(MuseWebhookEvent.event_id == event_id).first():
            return {"status": "duplicate", "event_id": event_id}
        db.add(MuseWebhookEvent(provider="video_engine", event_id=event_id, payload=payload))
        job_id = payload.get("job_id")
        if job_id:
            p = db.query(MuseVideoProject).filter(MuseVideoProject.render_job_id == job_id).first()
            if p:
                new_status = payload.get("status", "")
                if new_status == "completed":
                    p.render_status = "completed"
                    p.render_url = payload.get("render_url", p.render_url)
                    if p.render_hold_id:
                        commit_hold(db, workspace_id=p.workspace_id, hold_id=p.render_hold_id)
                elif new_status == "failed":
                    p.render_status = "failed"
                    p.render_error = payload.get("error", "Render failed")
                    if p.render_hold_id:
                        refund_hold(db, workspace_id=p.workspace_id, hold_id=p.render_hold_id, reason=p.render_error)
                record_audit(
                    db,
                    workspace_id=p.workspace_id,
                    actor_type="system",
                    actor_id="video_engine_webhook",
                    event_type=f"video.render_{new_status}",
                    resource_type="muse_video_project",
                    resource_id=p.id,
                    details={"job_id": job_id, "event_id": event_id},
                )
        db.commit()
    return {"status": "accepted", "event_id": event_id}


@router.post("/webhooks/fal")
async def fal_webhook(
    request: Request,
    x_muse_timestamp: str | None = Header(default=None),
    x_muse_signature: str | None = Header(default=None),
    x_muse_event_id: str | None = Header(default=None),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_webhook_signature(
        secret=settings.FAL_WEBHOOK_SECRET,
        timestamp=x_muse_timestamp,
        signature=x_muse_signature,
        raw_body=raw_body,
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

    payload = await request.json()
    event_id = x_muse_event_id or payload.get("request_id") or str(uuid4())
    with AdminSessionLocal() as db:
        if db.query(MuseWebhookEvent).filter(MuseWebhookEvent.event_id == event_id).first():
            return {"status": "duplicate", "event_id": event_id}
        db.add(MuseWebhookEvent(provider="fal", event_id=event_id, payload=payload))
        req_id = payload.get("request_id")
        if req_id:
            clip = db.query(MuseAiVideoClip).filter(MuseAiVideoClip.provider_job_id == req_id).first()
            if clip:
                st = payload.get("status", "")
                if st == "OK" or st == "completed":
                    clip.status = "completed"
                    clip.video_url = (payload.get("video") or {}).get("url") or payload.get("video_url") or clip.video_url
                    if clip.points_hold_id:
                        commit_hold(db, workspace_id=clip.workspace_id, hold_id=clip.points_hold_id)
                elif st in ("ERROR", "failed"):
                    clip.status = "failed"
                    clip.error_message = payload.get("error", "fal.ai generation failed")
                    if clip.points_hold_id:
                        refund_hold(db, workspace_id=clip.workspace_id, hold_id=clip.points_hold_id, reason=clip.error_message)
        db.commit()
    return {"status": "accepted", "event_id": event_id}
