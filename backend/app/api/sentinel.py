from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.gateway.tools import compute_content_hash, record_audit
from app.models.core_engine import AgentRegistry, ContentItem
from app.models.foundation import Approval, AuditEvent, Policy, UsageRecord
from app.services.events import emit_event
from app.schemas.core_engine import (
    AgentRegistryResponse,
    ApprovalDecisionRequest,
    ApprovalResponse,
    AuditEventResponse,
    KillSwitchRequest,
    PolicyCreateRequest,
    PolicyResponse,
    UsageSummaryResponse,
)

router = APIRouter(prefix="/sentinel", tags=["Sentinel"])

DEFAULT_AGENTS = [
    ("Autopilot Goal Agent", "orbit", "Turn one goal into finished, coordinated work.", ["plan_goal", "create_task", "read_memory"]),
    ("Business Ops Agent", "orbit", "Surface what needs attention before it costs money.", ["check_inventory", "draft_invoice", "send_payment_reminder"]),
    ("Clarity Brand Audit", "clarity", "Keep the brand clear and consistent.", ["audit_brand", "read_brand_profile"]),
    ("AI Visibility Agent", "clarity", "Show whether AI assistants recommend the brand, and how to improve.", ["run_visibility_check", "create_muse_brief"]),
    ("Competitor & Market Watch Agent", "clarity", "Spot competitor moves early.", ["record_competitor_snapshot", "create_alert"]),
    ("Muse Content Agent", "muse", "Produce regular, on-brand content quickly.", ["draft_content", "check_brand_voice", "publish_content"]),
    ("Lead Nurture Agent", "lead_master", "Follow up every lead on time.", ["score_lead", "send_email", "send_whatsapp", "book_call"]),
    ("Customer Support Agent", "store_manager", "Give buyers quick, consistent answers.", ["read_catalogue", "read_verified_order", "send_support_reply"]),
    ("Predictive & Experiment Agent", "pulse", "Test and learn before and after posting.", ["forecast_reach", "launch_experiment"]),
]


@router.get("/policies", response_model=list[PolicyResponse])
def list_policies(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[PolicyResponse]:
    rows = db.query(Policy).filter(Policy.workspace_id == ctx.workspace.id).order_by(desc(Policy.created_at)).all()
    return [PolicyResponse.model_validate(r) for r in rows]


@router.post("/policies", response_model=PolicyResponse, status_code=status.HTTP_201_CREATED)
def create_policy(
    body: PolicyCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("policies:manage")),
    db: Session = Depends(get_db),
) -> PolicyResponse:
    policy = Policy(workspace_id=ctx.workspace.id, **body.model_dump())
    db.add(policy)
    db.flush()
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="policy.created",
        resource_type="policy",
        resource_id=policy.id,
        details={"name": policy.name, "action": policy.action, "tool": policy.tool_name},
    )
    return PolicyResponse.model_validate(policy)


@router.delete("/policies/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_policy(
    policy_id: str,
    ctx: WorkspaceContext = Depends(require_permission("policies:manage")),
    db: Session = Depends(get_db),
) -> None:
    policy = db.query(Policy).filter(Policy.id == policy_id, Policy.workspace_id == ctx.workspace.id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    db.delete(policy)
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="policy.deleted",
        resource_type="policy",
        resource_id=policy_id,
    )


@router.get("/approvals", response_model=list[ApprovalResponse])
def list_approvals(
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[ApprovalResponse]:
    q = db.query(Approval).filter(Approval.workspace_id == ctx.workspace.id)
    if status_filter:
        q = q.filter(Approval.status == status_filter)
    rows = q.order_by(desc(Approval.created_at)).all()
    return [ApprovalResponse.model_validate(r) for r in rows]


@router.post("/approvals/{approval_id}/decide", response_model=ApprovalResponse)
def decide_approval(
    approval_id: str,
    body: ApprovalDecisionRequest,
    ctx: WorkspaceContext = Depends(require_permission("approvals:decide")),
    db: Session = Depends(get_db),
) -> ApprovalResponse:
    approval = (
        db.query(Approval)
        .filter(Approval.id == approval_id, Approval.workspace_id == ctx.workspace.id)
        .first()
    )
    if not approval:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")

    if body.edited_payload is not None:
        new_hash = compute_content_hash(body.edited_payload)
        if new_hash != approval.content_hash:
            approval.payload = body.edited_payload
            approval.content_hash = new_hash
            # Rule #2: Any changed wording invalidates prior approval and requires fresh sign-off
            if approval.status == "approved":
                approval.status = "invalidated"
                record_audit(
                    db,
                    workspace_id=ctx.workspace.id,
                    actor_type="user",
                    actor_id=ctx.user.id,
                    event_type="approval.invalidated_on_edit",
                    resource_type="approval",
                    resource_id=approval.id,
                )
                db.flush()
                return ApprovalResponse.model_validate(approval)

    approval.status = body.decision
    approval.decided_by = ctx.user.id
    approval.decided_at = datetime.now(timezone.utc)
    approval.decision_note = body.decision_note
    db.flush()

    # Keep linked Muse ContentItem status synchronized with Sentinel decision
    linked_items = (
        db.query(ContentItem)
        .filter(ContentItem.workspace_id == ctx.workspace.id, ContentItem.approval_id == approval.id)
        .all()
    )
    for item in linked_items:
        if body.decision == "approved" and item.status == "in_review":
            item.status = "approved"
            emit_event(
                db,
                workspace_id=ctx.workspace.id,
                event_type="content.approved",
                aggregate_type="content_item",
                aggregate_id=item.id,
                payload={"approval_id": approval.id, "decided_by": ctx.user.id},
                idempotency_key=f"content.approved:{item.id}:{approval.id}",
            )
        elif body.decision == "rejected" and item.status in ("in_review", "approved", "scheduled"):
            item.status = "draft"
            item.failure_reason = body.decision_note or "Rejected in Sentinel review"

    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type=f"approval.{body.decision}",
        resource_type="approval",
        resource_id=approval.id,
        details={"tool_name": approval.tool_name, "note": body.decision_note},
    )
    return ApprovalResponse.model_validate(approval)


@router.get("/audit", response_model=list[AuditEventResponse])
def search_audit_events(
    q: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    ctx: WorkspaceContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> list[AuditEventResponse]:
    query = db.query(AuditEvent).filter(AuditEvent.workspace_id == ctx.workspace.id)
    if event_type:
        query = query.filter(AuditEvent.event_type.ilike(f"%{event_type}%"))
    if q:
        query = query.filter(
            (AuditEvent.event_type.ilike(f"%{q}%"))
            | (AuditEvent.actor_id.ilike(f"%{q}%"))
            | (AuditEvent.resource_type.ilike(f"%{q}%"))
        )
    rows = query.order_by(desc(AuditEvent.created_at)).limit(limit).all()
    return [AuditEventResponse.model_validate(r) for r in rows]


@router.post("/kill-switch")
def toggle_kill_switch(
    body: KillSwitchRequest,
    ctx: WorkspaceContext = Depends(require_permission("policies:manage")),
    db: Session = Depends(get_db),
) -> dict:
    ctx.workspace.kill_switch_active = body.active
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="sentinel.kill_switch_toggled",
        resource_type="workspace",
        resource_id=ctx.workspace.id,
        details={"active": body.active},
    )
    return {"kill_switch_active": ctx.workspace.kill_switch_active}


@router.get("/agents", response_model=list[AgentRegistryResponse])
def list_agents(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[AgentRegistryResponse]:
    existing = db.query(AgentRegistry).filter(AgentRegistry.workspace_id == ctx.workspace.id).all()
    if not existing:
        for name, product_key, motive, tools in DEFAULT_AGENTS:
            row = AgentRegistry(
                workspace_id=ctx.workspace.id,
                agent_name=name,
                product_key=product_key,
                motive=motive,
                allowed_tools=tools,
                is_enabled=True,
            )
            db.add(row)
        db.flush()
        existing = db.query(AgentRegistry).filter(AgentRegistry.workspace_id == ctx.workspace.id).all()
    return [AgentRegistryResponse.model_validate(a) for a in existing]


@router.get("/usage", response_model=UsageSummaryResponse)
def get_usage_summary(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> UsageSummaryResponse:
    rows = (
        db.query(UsageRecord)
        .filter(UsageRecord.workspace_id == ctx.workspace.id)
        .order_by(desc(UsageRecord.created_at))
        .limit(100)
        .all()
    )
    return UsageSummaryResponse(
        total_calls=len(rows),
        total_tokens=sum(r.total_tokens for r in rows),
        total_cost_usd=round(sum(float(r.cost_usd) for r in rows), 6),
        simulated_calls=sum(1 for r in rows if r.is_simulated),
        records=[
            {
                "id": r.id,
                "provider": r.provider,
                "model": r.model,
                "operation": r.operation,
                "total_tokens": r.total_tokens,
                "cost_usd": float(r.cost_usd),
                "is_simulated": r.is_simulated,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    )
