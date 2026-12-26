"""Phase 1 Muse foundation APIs: Points wallet, durable jobs/DLQ, domain events, and versioned Orbit agent tools."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.muse_agent import generate_content_draft
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.core.plans import PLANS, POINTS_COST_CATALOG, get_plan_limits
from app.gateway.tools import compute_content_hash, execute_through_gateway, record_audit
from app.integrations.adapters import social_publisher
from app.models.core_engine import BrandProfile, Campaign, ContentItem
from app.repositories.muse_repository import (
    SqlAlchemyContentRepository,
    SqlAlchemyEventRepository,
    SqlAlchemyJobRepository,
)
from app.services.events import emit_event
from app.services.jobs import enqueue_job, retry_dead_letter_job
from app.services.points import get_points_summary

router = APIRouter(tags=["Muse Foundations & Orbit Tools"])


# --- Points Wallet & Plans ---

@router.get("/muse/points")
def read_muse_points(
    limit: int = Query(default=25, ge=1, le=100),
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    plan = get_plan_limits(ctx.workspace.credit_plan)
    summary = get_points_summary(db, ctx.workspace, limit=limit)
    return {
        "plan": {
            "code": plan.code,
            "name": plan.name,
            "monthly_llm_budget_usd": float(ctx.workspace.monthly_llm_budget_usd)
            if ctx.workspace.monthly_llm_budget_usd is not None
            else plan.monthly_llm_budget_usd,
            "daily_autopilot_posts": plan.daily_autopilot_posts,
            "max_social_accounts": plan.max_social_accounts,
        },
        "cost_catalog": POINTS_COST_CATALOG,
        "available_plans": [
            {
                "code": p.code,
                "name": p.name,
                "monthly_price_inr": p.monthly_price_inr,
                "included_points": p.included_points,
                "monthly_llm_budget_usd": p.monthly_llm_budget_usd,
                "daily_autopilot_posts": p.daily_autopilot_posts,
                "description": p.description,
            }
            for p in PLANS.values()
        ],
        **summary,
    }


# --- Durable Jobs & DLQ ---

class EnqueueHeartbeatRequest(BaseModel):
    note: str = Field(default="ok", max_length=255)
    idempotency_key: str | None = Field(default=None, max_length=128)


@router.get("/muse/jobs")
def list_muse_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    repo = SqlAlchemyJobRepository(db)
    jobs = repo.list_recent(ctx.workspace.id, limit=limit)
    if status_filter:
        jobs = [j for j in jobs if j.status == status_filter]
    return [
        {
            "id": j.id,
            "job_type": j.job_type,
            "queue_name": j.queue_name,
            "status": j.status,
            "attempts": j.attempts,
            "max_attempts": j.max_attempts,
            "error_message": j.error_message,
            "next_retry_at": j.next_retry_at.isoformat() if j.next_retry_at else None,
            "dead_lettered_at": j.dead_lettered_at.isoformat() if j.dead_lettered_at else None,
            "completed_at": j.completed_at.isoformat() if j.completed_at else None,
            "request_id": j.request_id,
            "created_at": j.created_at.isoformat(),
        }
        for j in jobs
    ]


@router.post("/muse/jobs/{job_id}/retry")
def retry_failed_job(
    job_id: str,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = retry_dead_letter_job(db, workspace_id=ctx.workspace.id, job_id=job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retryable job not found")
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="job.retried",
        resource_type="muse_job",
        resource_id=job.id,
    )
    return {"id": job.id, "status": job.status, "attempts": job.attempts}


# --- Transactional Outbox Domain Events ---

@router.get("/muse/events")
def list_domain_events(
    limit: int = Query(default=50, ge=1, le=200),
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    events = SqlAlchemyEventRepository(db).list_recent(ctx.workspace.id, limit=limit)
    return [
        {
            "id": e.id,
            "event_type": e.event_type,
            "aggregate_type": e.aggregate_type,
            "aggregate_id": e.aggregate_id,
            "payload": e.payload,
            "status": e.status,
            "attempts": e.attempts,
            "published_at": e.published_at.isoformat() if e.published_at else None,
            "created_at": e.created_at.isoformat(),
        }
        for e in events
    ]


# --- Versioned Orbit Agent Tools (OpenAPI-documented, idempotent) ---

class ToolCreateDraftRequest(BaseModel):
    idempotency_key: str = Field(min_length=4, max_length=128)
    title: str = Field(min_length=2, max_length=255)
    brief: str = Field(min_length=3, max_length=2000)
    content_type: str = Field(pattern="^(post|caption|video_script|lesson_script|email|campaign_plan)$", default="post")
    language: str = Field(pattern="^(en|hi|hinglish)$", default="en")
    platform: str = Field(default="linkedin", max_length=64)
    campaign_id: str | None = None


class ToolGenerateCampaignRequest(BaseModel):
    idempotency_key: str = Field(min_length=4, max_length=128)
    name: str = Field(min_length=2, max_length=255)
    channel: str = Field(default="multi", max_length=64)
    goal_id: str | None = None
    post_count: int = Field(default=3, ge=1, le=10)
    brief: str = Field(min_length=3, max_length=2000)
    language: str = Field(pattern="^(en|hi|hinglish)$", default="en")


class ToolRequestApprovalRequest(BaseModel):
    idempotency_key: str = Field(min_length=4, max_length=128)
    content_item_id: str


class ToolSchedulePostRequest(BaseModel):
    idempotency_key: str = Field(min_length=4, max_length=128)
    content_item_id: str
    scheduled_for: datetime


class ToolPublishPostRequest(BaseModel):
    idempotency_key: str = Field(min_length=4, max_length=128)
    content_item_id: str


class ToolResponse(BaseModel):
    status: str
    idempotency_key: str
    data: dict[str, Any]


@router.post("/muse/v1/tools/create_draft", response_model=ToolResponse, status_code=status.HTTP_201_CREATED)
def tool_create_draft(
    body: ToolCreateDraftRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> ToolResponse:
    existing = (
        db.query(ContentItem)
        .filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.brief_source == f"orbit_tool:{body.idempotency_key}")
        .first()
    )
    if existing:
        return ToolResponse(
            status="duplicate",
            idempotency_key=body.idempotency_key,
            data={"content_item_id": existing.id, "status": existing.status, "title": existing.title},
        )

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
        brief_source=f"orbit_tool:{body.idempotency_key}",
        voice_profile_version=profile.version if profile else None,
        status="draft",
        content_hash=compute_content_hash({"title": body.title.strip(), "body": draft["body"], "platform": body.platform}),
        history=[{"version": 1, "body": draft["body"], "at": datetime.now(timezone.utc).isoformat()}],
        is_simulated=draft["is_simulated"],
    )
    db.add(item)
    db.flush()
    emit_event(
        db,
        workspace_id=ctx.workspace.id,
        event_type="content.drafted",
        aggregate_type="content_item",
        aggregate_id=item.id,
        payload={"platform": item.platform, "source": "orbit_tool"},
        idempotency_key=f"content.drafted:{item.id}",
    )
    return ToolResponse(
        status="ok",
        idempotency_key=body.idempotency_key,
        data={"content_item_id": item.id, "status": item.status, "title": item.title, "is_simulated": item.is_simulated},
    )


@router.post("/muse/v1/tools/generate_campaign", response_model=ToolResponse, status_code=status.HTTP_201_CREATED)
def tool_generate_campaign(
    body: ToolGenerateCampaignRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> ToolResponse:
    tracking_code = f"ms-{body.idempotency_key[:16]}"
    existing = (
        db.query(Campaign)
        .filter(Campaign.workspace_id == ctx.workspace.id, Campaign.tracking_code == tracking_code)
        .first()
    )
    if existing:
        items = db.query(ContentItem).filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.campaign_id == existing.id).all()
        return ToolResponse(
            status="duplicate",
            idempotency_key=body.idempotency_key,
            data={"campaign_id": existing.id, "content_item_ids": [i.id for i in items]},
        )

    campaign = Campaign(
        workspace_id=ctx.workspace.id,
        goal_id=body.goal_id,
        name=body.name.strip(),
        channel=body.channel,
        status="draft",
        tracking_code=tracking_code,
    )
    db.add(campaign)
    db.flush()

    created_ids: list[str] = []
    for idx in range(1, body.post_count + 1):
        draft = generate_content_draft(
            db,
            workspace_id=ctx.workspace.id,
            brief=f"{body.brief} (Part {idx}/{body.post_count})",
            content_type="post",
            language=body.language,
            platform="linkedin" if body.channel == "multi" else body.channel,
        )
        item = ContentItem(
            workspace_id=ctx.workspace.id,
            campaign_id=campaign.id,
            title=f"{body.name.strip()} — Post {idx}",
            content_type="post",
            language=body.language,
            platform="linkedin" if body.channel == "multi" else body.channel,
            body=draft["body"],
            variants=draft["variants"],
            brand_check_score=draft["brand_check_score"],
            brief_source="orbit_campaign_tool",
            status="draft",
            content_hash=compute_content_hash({"title": f"{body.name.strip()} — Post {idx}", "body": draft["body"]}),
            is_simulated=draft["is_simulated"],
        )
        db.add(item)
        db.flush()
        created_ids.append(item.id)
        emit_event(
            db,
            workspace_id=ctx.workspace.id,
            event_type="content.drafted",
            aggregate_type="content_item",
            aggregate_id=item.id,
            payload={"campaign_id": campaign.id, "part": idx},
            idempotency_key=f"content.drafted:{item.id}",
        )

    return ToolResponse(
        status="ok",
        idempotency_key=body.idempotency_key,
        data={"campaign_id": campaign.id, "content_item_ids": created_ids, "status": "draft"},
    )


@router.post("/muse/v1/tools/request_approval", response_model=ToolResponse)
def tool_request_approval(
    body: ToolRequestApprovalRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> ToolResponse:
    item = SqlAlchemyContentRepository(db).get_by_id(ctx.workspace.id, body.content_item_id)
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
        idempotency_key=body.idempotency_key,
    )
    if gw.approval_id:
        item.approval_id = gw.approval_id
        item.status = "in_review"
    db.flush()
    return ToolResponse(
        status=gw.status,
        idempotency_key=body.idempotency_key,
        data={"content_item_id": item.id, "approval_id": gw.approval_id, "item_status": item.status},
    )


@router.post("/muse/v1/tools/schedule_post", response_model=ToolResponse)
def tool_schedule_post(
    body: ToolSchedulePostRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> ToolResponse:
    item = SqlAlchemyContentRepository(db).get_by_id(ctx.workspace.id, body.content_item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")
    if item.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only approved items can be scheduled (current status: '{item.status}').",
        )
    item.scheduled_for = body.scheduled_for
    item.status = "scheduled"
    job, created = enqueue_job(
        db,
        workspace_id=ctx.workspace.id,
        job_type="publish_content",
        queue_name="publishing",
        payload={"content_item_id": item.id},
        idempotency_key=body.idempotency_key,
        run_at=body.scheduled_for,
    )
    return ToolResponse(
        status="ok" if created else "duplicate",
        idempotency_key=body.idempotency_key,
        data={"content_item_id": item.id, "job_id": job.id, "scheduled_for": body.scheduled_for.isoformat(), "status": item.status},
    )


@router.post("/muse/v1/tools/publish_post", response_model=ToolResponse)
def tool_publish_post(
    body: ToolPublishPostRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> ToolResponse:
    item = SqlAlchemyContentRepository(db).get_by_id(ctx.workspace.id, body.content_item_id)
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
        idempotency_key=body.idempotency_key,
        executor=lambda: social_publisher.publish(item.platform, item.title, item.body),
    )
    if gw.status not in ("executed", "duplicate"):
        item.failure_reason = gw.reason
        emit_event(
            db,
            workspace_id=ctx.workspace.id,
            event_type="content.failed",
            aggregate_type="content_item",
            aggregate_id=item.id,
            payload={"reason": gw.reason},
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=gw.reason or "Approval required before publishing")
    item.status = "published"
    item.failure_reason = None
    emit_event(
        db,
        workspace_id=ctx.workspace.id,
        event_type="content.published",
        aggregate_type="content_item",
        aggregate_id=item.id,
        payload={"platform": item.platform, "is_simulated": True},
        idempotency_key=f"content.published:{item.id}:v{item.version}",
    )
    return ToolResponse(
        status=gw.status,
        idempotency_key=body.idempotency_key,
        data={"content_item_id": item.id, "status": item.status, "publish_result": gw.output},
    )


@router.get("/muse/v1/tools/get_content_status")
def tool_get_content_status(
    content_item_id: str = Query(...),
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    item = SqlAlchemyContentRepository(db).get_by_id(ctx.workspace.id, content_item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")
    return {
        "content_item_id": item.id,
        "status": item.status,
        "platform": item.platform,
        "version": item.version,
        "approval_id": item.approval_id,
        "scheduled_for": item.scheduled_for.isoformat() if item.scheduled_for else None,
        "failure_reason": item.failure_reason,
        "is_simulated": item.is_simulated,
    }


@router.get("/muse/v1/tools/get_performance_summary")
def tool_get_performance_summary(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    items = SqlAlchemyContentRepository(db).list_by_workspace(ctx.workspace.id, limit=500)
    by_status: dict[str, int] = {}
    for item in items:
        by_status[item.status] = by_status.get(item.status, 0) + 1
    return {
        "workspace_id": ctx.workspace.id,
        "total_items": len(items),
        "by_status": by_status,
        "metric_source": "internal_content_status",
        "is_simulated": any(i.is_simulated for i in items),
    }
