from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.muse_agent import generate_content_draft
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.gateway.tools import compute_content_hash, execute_through_gateway, record_audit
from app.models.core_engine import (
    Booking,
    BrandProfile,
    Campaign,
    ContentItem,
    Goal,
    Lead,
    Task,
    TaskDependency,
)
from app.models.foundation import Approval, BusinessMemory, Notification
from app.orchestrator.planner import plan_goal
from app.schemas.core_engine import (
    PlanGoalRequest,
    PlanGoalResponse,
    PlannedTaskSchema,
    SaveGoalPlanRequest,
)
from app.services.campaign_report import can_transition_task, compute_funnel_report

router = APIRouter(prefix="/orbit", tags=["Orbit"])


@router.post("/plan", response_model=PlanGoalResponse)
def generate_goal_plan(
    body: PlanGoalRequest,
    ctx: WorkspaceContext = Depends(require_permission("goals:write")),
    db: Session = Depends(get_db),
) -> PlanGoalResponse:
    planned = plan_goal(
        db,
        workspace_id=ctx.workspace.id,
        goal_title=body.title,
        target_metric=body.target_metric,
        target_value=body.target_value,
        deadline_days=body.deadline_days,
    )
    return PlanGoalResponse(
        goal=body.model_dump(),
        tasks=[PlannedTaskSchema(**t) for t in planned],
    )


@router.post("/goals", status_code=status.HTTP_201_CREATED)
def save_goal_plan(
    body: SaveGoalPlanRequest,
    ctx: WorkspaceContext = Depends(require_permission("goals:write")),
    db: Session = Depends(get_db),
) -> dict:
    goal = Goal(
        workspace_id=ctx.workspace.id,
        title=body.title,
        description=body.description,
        target_metric=body.target_metric,
        target_value=body.target_value,
        deadline=datetime.now(timezone.utc) + timedelta(days=body.deadline_days),
        status="active" if body.accept_plan else "planned",
        plan_accepted=body.accept_plan,
        created_by=ctx.user.id,
        plan_approved_at=datetime.now(timezone.utc) if body.accept_plan else None,
    )
    db.add(goal)
    db.flush()

    temp_to_id: dict[str, str] = {}
    created_tasks: list[dict] = []
    for idx, t in enumerate(body.tasks):
        task = Task(
            workspace_id=ctx.workspace.id,
            goal_id=goal.id,
            title=t.title,
            agent_name=t.agent_name,
            input_payload=t.input_payload,
            expected_output=t.expected_output,
            risk_level=t.risk_level,
            status="pending",
            order_index=idx,
        )
        db.add(task)
        db.flush()
        temp_to_id[t.temp_id] = task.id
        created_tasks.append({"id": task.id, "title": task.title, "agent_name": task.agent_name, "risk_level": task.risk_level, "status": task.status})

    for t in body.tasks:
        for dep in t.depends_on:
            if dep in temp_to_id and t.temp_id in temp_to_id:
                db.add(
                    TaskDependency(
                        workspace_id=ctx.workspace.id,
                        task_id=temp_to_id[t.temp_id],
                        depends_on_task_id=temp_to_id[dep],
                    )
                )

    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="goal.plan_saved",
        resource_type="goal",
        resource_id=goal.id,
        details={"title": goal.title, "task_count": len(created_tasks), "accepted": body.accept_plan},
    )
    return {"id": goal.id, "title": goal.title, "status": goal.status, "tasks": created_tasks}


@router.get("/goals")
def list_goals(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    goals = db.query(Goal).filter(Goal.workspace_id == ctx.workspace.id).order_by(desc(Goal.created_at)).all()
    results = []
    for g in goals:
        tasks = db.query(Task).filter(Task.goal_id == g.id).order_by(Task.order_index).all()
        results.append(
            {
                "id": g.id,
                "title": g.title,
                "target_metric": g.target_metric,
                "target_value": g.target_value,
                "current_value": g.current_value,
                "status": g.status,
                "plan_accepted": g.plan_accepted,
                "tasks": [
                    {
                        "id": t.id,
                        "title": t.title,
                        "agent_name": t.agent_name,
                        "risk_level": t.risk_level,
                        "status": t.status,
                    }
                    for t in tasks
                ],
            }
        )
    return results


class TaskActionRequest(BaseModel):
    action: str = Field(pattern="^(retry|cancel|resume)$")


@router.get("/goals/{goal_id}")
def get_goal_detail(
    goal_id: str,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict:
    goal = db.query(Goal).filter(Goal.id == goal_id, Goal.workspace_id == ctx.workspace.id).first()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")

    tasks = db.query(Task).filter(Task.goal_id == goal.id).order_by(Task.order_index).all()
    campaign = db.query(Campaign).filter(Campaign.goal_id == goal.id, Campaign.workspace_id == ctx.workspace.id).first()

    content_items = (
        db.query(ContentItem).filter(ContentItem.campaign_id == campaign.id).all() if campaign else []
    )
    leads = db.query(Lead).filter(Lead.campaign_id == campaign.id).all() if campaign else []
    lead_ids = [l.id for l in leads]
    booked_count = (
        db.query(Booking).filter(Booking.workspace_id == ctx.workspace.id, Booking.lead_id.in_(lead_ids)).count()
        if lead_ids
        else 0
    )

    report = compute_funnel_report(
        content_count=len(content_items),
        approved_count=sum(1 for c in content_items if c.status in ("approved", "scheduled", "published")),
        published_count=sum(1 for c in content_items if c.status == "published"),
        leads_count=len(leads),
        qualified_count=sum(1 for l in leads if l.score >= 70 or l.stage in ("qualified", "booked", "won")),
        booked_count=booked_count,
        target_value=goal.target_value,
    )

    return {
        "id": goal.id,
        "title": goal.title,
        "target_metric": goal.target_metric,
        "target_value": goal.target_value,
        "status": goal.status,
        "plan_accepted": goal.plan_accepted,
        "campaign": {
            "id": campaign.id,
            "name": campaign.name,
            "tracking_code": campaign.tracking_code,
            "lead_form_url": f"/lead-form/{ctx.workspace.slug}?src=campaign&ref={campaign.tracking_code}",
        }
        if campaign
        else None,
        "report": report,
        "tasks": [
            {
                "id": t.id,
                "title": t.title,
                "agent_name": t.agent_name,
                "risk_level": t.risk_level,
                "status": t.status,
                "expected_output": t.expected_output,
                "error_message": t.error_message,
            }
            for t in tasks
        ],
    }


@router.post("/goals/{goal_id}/execute")
def execute_goal_step(
    goal_id: str,
    ctx: WorkspaceContext = Depends(require_permission("goals:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Idempotently execute the connected P0 campaign setup for a goal."""
    goal = db.query(Goal).filter(Goal.id == goal_id, Goal.workspace_id == ctx.workspace.id).first()
    if not goal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")

    # Ensure campaign exists
    campaign = db.query(Campaign).filter(Campaign.goal_id == goal.id, Campaign.workspace_id == ctx.workspace.id).first()
    if not campaign:
        campaign = Campaign(
            workspace_id=ctx.workspace.id,
            goal_id=goal.id,
            name=f"Campaign: {goal.title[:80]}",
            channel="multi",
            status="active",
            tracking_code=f"vst-{uuid4().hex[:8]}",
        )
        db.add(campaign)
        db.flush()

    # Ensure at least one Muse draft linked to campaign (idempotent check)
    content = db.query(ContentItem).filter(ContentItem.campaign_id == campaign.id).first()
    if not content:
        profile = (
            db.query(BrandProfile)
            .filter(BrandProfile.workspace_id == ctx.workspace.id)
            .order_by(desc(BrandProfile.is_approved), desc(BrandProfile.version))
            .first()
        )
        draft = generate_content_draft(
            db,
            workspace_id=ctx.workspace.id,
            brief=goal.title,
            content_type="post",
            language="hinglish",
            platform="instagram",
            voice=profile.voice if profile else "",
            words_to_use=profile.words_to_use if profile else [],
            words_to_avoid=profile.words_to_avoid if profile else [],
        )
        content = ContentItem(
            workspace_id=ctx.workspace.id,
            campaign_id=campaign.id,
            title=f"Launch Post: {goal.title[:60]}",
            content_type="post",
            language="hinglish",
            platform="instagram",
            body=draft["body"],
            variants=draft["variants"],
            brand_check_score=draft["brand_check_score"],
            brief_source="orbit_autopilot",
            status="in_review",
            content_hash=compute_content_hash({"title": f"Launch Post: {goal.title[:60]}", "body": draft["body"], "platform": "instagram"}),
            tracking_link=f"/lead-form/{ctx.workspace.slug}?src=instagram&ref={campaign.tracking_code}",
            is_simulated=draft["is_simulated"],
        )
        db.add(content)
        db.flush()

        gw = execute_through_gateway(
            db,
            workspace_id=ctx.workspace.id,
            agent_name="Autopilot Goal Agent",
            tool_name="publish_content",
            action_type="publish",
            channel="instagram",
            payload={"title": content.title, "body": content.body, "platform": "instagram"},
            idempotency_key=f"goal-{goal.id}-launch-approval",
        )
        content.approval_id = gw.approval_id

    # Mark tasks cleanly without corrupting already-completed or failed siblings
    tasks = db.query(Task).filter(Task.goal_id == goal.id).order_by(Task.order_index).all()
    for t in tasks:
        if t.status == "pending":
            if t.agent_name == "Sentinel":
                t.status = "waiting_approval"
            elif t.agent_name in ("Clarity Brand Audit", "AI Visibility Agent", "Muse Content Agent"):
                t.status = "completed"

    goal.status = "active"
    db.add(
        Notification(
            workspace_id=ctx.workspace.id,
            title="Campaign draft ready for approval",
            body=f"Orbit created a draft and queued it in Sentinel for goal: {goal.title}.",
            category="approval",
            link="/app/sentinel",
        )
    )
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="agent",
        actor_id="Autopilot Goal Agent",
        event_type="goal.campaign_started",
        resource_type="goal",
        resource_id=goal.id,
        details={"campaign_id": campaign.id, "tracking_code": campaign.tracking_code},
    )
    return {"goal_id": goal.id, "campaign_id": campaign.id, "tracking_code": campaign.tracking_code, "status": goal.status}


@router.post("/tasks/{task_id}/action")
def task_action(
    task_id: str,
    body: TaskActionRequest,
    ctx: WorkspaceContext = Depends(require_permission("goals:write")),
    db: Session = Depends(get_db),
) -> dict:
    task = db.query(Task).filter(Task.id == task_id, Task.workspace_id == ctx.workspace.id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    if not can_transition_task(body.action, task.status):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot {body.action} task in status '{task.status}'",
        )
    if body.action == "cancel":
        task.status = "cancelled"
    else:
        task.status = "pending"
        task.error_message = None

    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type=f"task.{body.action}",
        resource_type="task",
        resource_id=task.id,
        details={"new_status": task.status},
    )
    return {"id": task.id, "status": task.status}


@router.get("/search")
def unified_search(
    q: str = Query(min_length=1),
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict:
    term = f"%{q.strip()}%"
    goals = db.query(Goal).filter(Goal.workspace_id == ctx.workspace.id, Goal.title.ilike(term)).limit(5).all()
    leads = db.query(Lead).filter(Lead.workspace_id == ctx.workspace.id, Lead.name.ilike(term)).limit(5).all()
    content = db.query(ContentItem).filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.title.ilike(term)).limit(5).all()
    memory = db.query(BusinessMemory).filter(BusinessMemory.workspace_id == ctx.workspace.id, BusinessMemory.title.ilike(term)).limit(5).all()
    return {
        "goals": [{"id": g.id, "title": g.title} for g in goals],
        "leads": [{"id": l.id, "name": l.name, "stage": l.stage} for l in leads],
        "content": [{"id": c.id, "title": c.title, "status": c.status} for c in content],
        "memory": [{"id": m.id, "title": m.title} for m in memory],
    }


@router.get("/notifications")
def list_notifications(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.query(Notification)
        .filter(Notification.workspace_id == ctx.workspace.id)
        .order_by(desc(Notification.created_at))
        .limit(20)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "body": n.body,
            "category": n.category,
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict:
    n = db.query(Notification).filter(Notification.id == notification_id, Notification.workspace_id == ctx.workspace.id).first()
    if not n:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    n.is_read = True
    return {"id": n.id, "is_read": True}
