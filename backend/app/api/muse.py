from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.muse_agent import generate_content_draft
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.gateway.tools import compute_content_hash, execute_through_gateway, record_audit
from app.integrations.adapters import social_publisher
from app.models.core_engine import BrandProfile, CalendarEntry, ContentItem
from app.models.foundation import Approval
from app.services.events import emit_event

router = APIRouter(tags=["Muse"])


class GenerateContentRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    brief: str = Field(min_length=3, max_length=2000)
    content_type: str = Field(pattern="^(post|caption|video_script|lesson_script|email|campaign_plan)$", default="post")
    language: str = Field(pattern="^(en|hi|hinglish)$", default="en")
    platform: str = Field(default="instagram", max_length=64)
    brief_source: str = "manual"
    campaign_id: str | None = None


class UpdateContentRequest(BaseModel):
    title: str | None = None
    body: str | None = None
    scheduled_for: datetime | None = None


def _serialize_content(item: ContentItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "campaign_id": item.campaign_id,
        "title": item.title,
        "content_type": item.content_type,
        "language": item.language,
        "platform": item.platform,
        "body": item.body,
        "variants": item.variants,
        "version": item.version,
        "history": item.history,
        "status": item.status,
        "approval_id": item.approval_id,
        "brand_check_score": item.brand_check_score,
        "tracking_link": item.tracking_link,
        "brief_source": item.brief_source,
        "scheduled_for": item.scheduled_for.isoformat() if item.scheduled_for else None,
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
    profile = (
        db.query(BrandProfile)
        .filter(BrandProfile.workspace_id == ctx.workspace.id)
        .order_by(desc(BrandProfile.is_approved), desc(BrandProfile.version))
        .first()
    )
    draft = generate_content_draft(
        db,
        workspace_id=ctx.workspace.id,
        brief=body.brief,
        content_type=body.content_type,
        language=body.language,
        platform=body.platform,
        voice=profile.voice if profile else "",
        words_to_use=profile.words_to_use if profile else [],
        words_to_avoid=profile.words_to_avoid if profile else [],
    )
    payload_hash = compute_content_hash({"title": body.title, "body": draft["body"], "platform": body.platform})
    item = ContentItem(
        workspace_id=ctx.workspace.id,
        campaign_id=body.campaign_id,
        title=body.title.strip(),
        content_type=body.content_type,
        language=body.language,
        platform=body.platform,
        body=draft["body"],
        variants=draft["variants"],
        brand_check_score=draft["brand_check_score"],
        brief_source=body.brief_source,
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

    payload = {"title": item.title, "body": item.body, "platform": item.platform}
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
        executor=lambda: social_publisher.publish(item.platform, item.title, item.body),
    )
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
    item.status = "published"
    item.failure_reason = None
    emit_event(
        db,
        workspace_id=ctx.workspace.id,
        event_type="content.published",
        aggregate_type="content_item",
        aggregate_id=item.id,
        payload={"platform": item.platform, "is_simulated": bool((gw.output or {}).get("is_simulated", True))},
        idempotency_key=f"content.published:{item.id}:v{item.version}",
    )
    db.flush()
    return {"item": _serialize_content(item), "publish_result": gw.output}
