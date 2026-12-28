from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.muse_agent import clone_post_original, generate_content_draft
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.gateway.tools import compute_content_hash, execute_through_gateway, record_audit
from app.integrations.social_publishers import SocialPublishError, dispatch_social_publish
from app.models.core_engine import CalendarEntry, ContentItem
from app.models.foundation import Approval
from app.models.muse_foundation import SocialConnection
from app.services.brand_context import brand_context_provider
from app.services.events import emit_event
from app.services.safe_fetch import SafeFetchError, extract_page, safe_fetch_html

router = APIRouter(tags=["Muse"])


class GenerateContentRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    brief: str = Field(min_length=3, max_length=2000)
    content_type: str = Field(
        pattern="^(post|caption|video_script|lesson_script|email|campaign_plan|reel_script|carousel|newsletter)$",
        default="post",
    )
    language: str = Field(pattern="^(en|hi|hinglish)$", default="en")
    platform: str = Field(default="instagram", max_length=64)
    brief_source: str = "manual"
    campaign_id: str | None = None
    sub_brand_id: str | None = None
    voice_profile_id: str | None = None
    source_url: str | None = None
    grounding_text: str = ""
    category: str = "general"


class UpdateContentRequest(BaseModel):
    title: str | None = None
    body: str | None = None
    category: str | None = None
    notes: str | None = None
    social_connection_id: str | None = None
    scheduled_for: datetime | None = None


def _serialize_content(item: ContentItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "campaign_id": item.campaign_id,
        "sub_brand_id": item.sub_brand_id,
        "voice_profile_id": item.voice_profile_id,
        "title": item.title,
        "content_type": item.content_type,
        "language": item.language,
        "platform": item.platform,
        "body": item.body,
        "variants": item.variants,
        "version": item.version,
        "history": item.history,
        "status": item.status,
        "category": item.category,
        "notes": item.notes,
        "reference_url": item.reference_url,
        "similarity_score": item.similarity_score,
        "grounding_source": item.grounding_source,
        "approval_id": item.approval_id,
        "social_connection_id": item.social_connection_id,
        "external_post_id": item.external_post_id,
        "brand_check_score": item.brand_check_score,
        "forbidden_violations": item.forbidden_violations or [],
        "media_asset_ids": item.media_asset_ids or [],
        "tracking_link": item.tracking_link,
        "brief_source": item.brief_source,
        "scheduled_for": item.scheduled_for.isoformat() if item.scheduled_for else None,
        "published_at": item.published_at.isoformat() if item.published_at else None,
        "failure_reason": item.failure_reason,
        "voice_profile_version": item.voice_profile_version,
        "is_simulated": item.is_simulated,
        "updated_at": item.updated_at.isoformat(),
    }


@router.get("/muse/items")
@router.get("/dream/items", include_in_schema=False)
def list_content_items(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(ContentItem)
        .filter(ContentItem.workspace_id == ctx.workspace.id)
        .order_by(desc(ContentItem.updated_at))
        .all()
    )
    return [_serialize_content(r) for r in rows]


@router.post("/muse/generate", status_code=status.HTTP_201_CREATED)
@router.post("/dream/generate", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def generate_content(
    body: GenerateContentRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    brand_ctx = brand_context_provider.resolve(
        db,
        workspace_id=ctx.workspace.id,
        language=body.language,
        sub_brand_id=body.sub_brand_id,
        voice_profile_id=body.voice_profile_id,
    )
    grounding = body.grounding_text or ""
    grounding_src: str | None = "pasted_text" if grounding.strip() else None
    if body.source_url:
        try:
            final_url, code, html = safe_fetch_html(body.source_url)
            page = extract_page(final_url, code, html, max_text_chars=4000)
            grounding = f"{page.title}\n{page.meta_description}\n{page.text}".strip()
            grounding_src = final_url
        except SafeFetchError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not fetch source URL: {exc}")

    draft = generate_content_draft(
        db,
        workspace_id=ctx.workspace.id,
        brief=body.brief,
        content_type=body.content_type,
        language=body.language,
        platform=body.platform,
        voice=brand_ctx.tone,
        persona=brand_ctx.persona,
        target_audience=brand_ctx.target_audience,
        guidelines=brand_ctx.guidelines,
        words_to_use=brand_ctx.preferred_phrases,
        words_to_avoid=brand_ctx.forbidden_phrases,
        grounding_text=grounding,
        sample_posts=brand_ctx.sample_posts,
    )
    payload_hash = compute_content_hash({"title": body.title, "body": draft["body"], "platform": body.platform})
    item = ContentItem(
        workspace_id=ctx.workspace.id,
        campaign_id=body.campaign_id,
        sub_brand_id=brand_ctx.sub_brand_id,
        voice_profile_id=brand_ctx.voice_profile_id,
        voice_profile_version=brand_ctx.voice_version,
        title=body.title.strip(),
        content_type=body.content_type,
        language=body.language,
        platform=body.platform,
        body=draft["body"],
        variants=draft["variants"],
        brand_check_score=draft["brand_check_score"],
        forbidden_violations=draft["forbidden_violations"],
        brief_source=body.brief_source,
        category=body.category or "general",
        grounding_source=grounding_src,
        status="draft",
        content_hash=payload_hash,
        history=[{"version": 1, "body": draft["body"], "at": datetime.now(timezone.utc).isoformat()}],
        is_simulated=draft["is_simulated"],
    )
    db.add(item)
    db.flush()
    item.tracking_link = f"/lead-form/{ctx.workspace.slug}?src={item.platform}&cid={item.id[:8]}"
    emit_event(
        db,
        workspace_id=ctx.workspace.id,
        event_type="content.drafted",
        aggregate_type="content_item",
        aggregate_id=item.id,
        payload={"platform": item.platform, "content_type": item.content_type},
        idempotency_key=f"content.drafted:{item.id}",
    )
    db.flush()
    return _serialize_content(item)


@router.patch("/muse/items/{item_id}")
@router.patch("/dream/items/{item_id}", include_in_schema=False)
def update_content_item(
    item_id: str,
    body: UpdateContentRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = db.query(ContentItem).filter(ContentItem.id == item_id, ContentItem.workspace_id == ctx.workspace.id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")

    text_changed = False
    if body.title is not None and body.title.strip() != item.title:
        item.title = body.title.strip()
        text_changed = True
    if body.body is not None and body.body != item.body:
        item.body = body.body
        item.version += 1
        item.history = [*item.history, {"version": item.version, "body": item.body, "at": datetime.now(timezone.utc).isoformat()}]
        text_changed = True

    if body.category is not None:
        item.category = body.category.strip() or "general"
    if body.notes is not None:
        item.notes = body.notes
    if body.social_connection_id is not None:
        item.social_connection_id = body.social_connection_id or None

    if body.scheduled_for is not None:
        item.scheduled_for = body.scheduled_for
        existing_cal = db.query(CalendarEntry).filter(CalendarEntry.content_item_id == item.id).first()
        if existing_cal:
            existing_cal.scheduled_date = body.scheduled_for
        else:
            db.add(
                CalendarEntry(
                    workspace_id=ctx.workspace.id,
                    content_item_id=item.id,
                    scheduled_date=body.scheduled_for,
                    channel=item.platform,
                )
            )

    # Non-negotiable rule #2: editing approved/scheduled wording invalidates prior approval
    if text_changed:
        item.content_hash = compute_content_hash({"title": item.title, "body": item.body, "platform": item.platform})
        if item.approval_id:
            approval = db.query(Approval).filter(Approval.id == item.approval_id).first()
            if approval and approval.status in ("approved", "pending"):
                approval.status = "invalidated"
        if item.status in ("approved", "scheduled", "in_review"):
            item.status = "draft"
            record_audit(
                db,
                workspace_id=ctx.workspace.id,
                actor_type="user",
                actor_id=ctx.user.id,
                event_type="content.approval_invalidated_on_edit",
                resource_type="content_item",
                resource_id=item.id,
            )

    db.flush()
    return _serialize_content(item)


@router.post("/muse/items/{item_id}/submit-review")
@router.post("/dream/items/{item_id}/submit-review", include_in_schema=False)
def submit_for_approval(
    item_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = db.query(ContentItem).filter(ContentItem.id == item_id, ContentItem.workspace_id == ctx.workspace.id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")

    payload = {"title": item.title, "body": item.body, "platform": item.platform}
    gw = execute_through_gateway(
        db,
        workspace_id=ctx.workspace.id,
        agent_name="Muse Content Agent",
        tool_name="publish_content",
        action_type="publish",
        channel=item.platform,
        payload=payload,
    )
    if gw.approval_id:
        item.approval_id = gw.approval_id
        item.content_hash = compute_content_hash(payload)
        item.status = "in_review"
    db.flush()
    return {"item": _serialize_content(item), "gateway_status": gw.status, "approval_id": gw.approval_id}


@router.post("/muse/items/{item_id}/publish")
@router.post("/dream/items/{item_id}/publish", include_in_schema=False)
def publish_content_item(
    item_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = db.query(ContentItem).filter(ContentItem.id == item_id, ContentItem.workspace_id == ctx.workspace.id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")

    conn = None
    if item.social_connection_id:
        conn = (
            db.query(SocialConnection)
            .filter(SocialConnection.workspace_id == ctx.workspace.id, SocialConnection.id == item.social_connection_id)
            .first()
        )
    elif item.platform.lower() in ("linkedin", "x", "twitter"):
        conn = (
            db.query(SocialConnection)
            .filter(
                SocialConnection.workspace_id == ctx.workspace.id,
                SocialConnection.platform == ("x" if item.platform.lower() == "twitter" else item.platform.lower()),
                SocialConnection.status == "connected",
            )
            .first()
        )

    payload = {"title": item.title, "body": item.body, "platform": item.platform}
    try:
        gw = execute_through_gateway(
            db,
            workspace_id=ctx.workspace.id,
            agent_name="Muse Content Agent",
            tool_name="publish_content",
            action_type="publish",
            channel=item.platform,
            payload=payload,
            approval_id=item.approval_id,
            idempotency_key=f"publish-{item.id}-v{item.version}",
            executor=lambda: dispatch_social_publish(
                platform=item.platform,
                title=item.title,
                body=item.body,
                connection=conn,
            ),
        )
    except SocialPublishError as exc:
        item.status = "failed"
        item.failure_reason = str(exc)[:500]
        emit_event(
            db,
            workspace_id=ctx.workspace.id,
            event_type="content.failed",
            aggregate_type="content_item",
            aggregate_id=item.id,
            payload={"reason": item.failure_reason},
        )
        db.flush()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=item.failure_reason)

    if gw.status != "executed":
        item.failure_reason = gw.reason
        emit_event(
            db,
            workspace_id=ctx.workspace.id,
            event_type="content.failed",
            aggregate_type="content_item",
            aggregate_id=item.id,
            payload={"reason": gw.reason},
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=gw.reason or "Valid Sentinel approval required before publishing",
        )
    out = gw.output or {}
    item.status = "published"
    item.failure_reason = None
    item.external_post_id = out.get("external_post_id")
    item.published_at = datetime.now(timezone.utc)
    item.is_simulated = bool(out.get("is_simulated", item.is_simulated))
    emit_event(
        db,
        workspace_id=ctx.workspace.id,
        event_type="content.published",
        aggregate_type="content_item",
        aggregate_id=item.id,
        payload={"platform": item.platform, "external_post_id": item.external_post_id, "is_simulated": item.is_simulated},
        idempotency_key=f"content.published:{item.id}:v{item.version}",
    )
    db.flush()
    return {"item": _serialize_content(item), "publish_result": out}
