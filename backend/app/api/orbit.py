from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.gateway.tools import record_audit
from app.models.core_engine import Goal, Task, TaskDependency
from app.orchestrator.planner import plan_goal
from app.schemas.core_engine import (
    PlanGoalRequest,
    PlanGoalResponse,
    PlannedTaskSchema,
    SaveGoalPlanRequest,
)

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
