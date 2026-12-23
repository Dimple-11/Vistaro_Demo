from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.lead_agent import draft_followup_sequence, score_lead
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db, set_workspace_rls
from app.gateway.tools import execute_through_gateway, record_audit
from app.integrations.adapters import email_adapter, whatsapp_adapter
from app.models.core_engine import Booking, Campaign, FollowUp, Lead, LeadActivity
from app.models.foundation import Workspace

router = APIRouter(prefix="/leads", tags=["Lead Master"])


class LeadCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    email: EmailStr | None = None
    phone: str | None = None
    source: str = "manual"
    tracking_code: str | None = None
    consent_given: bool = False
    notes: str = ""


class PublicLeadFormRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    email: EmailStr | None = None
    phone: str | None = None
    source: str = "web_form"
    tracking_code: str | None = None
    consent_given: bool
    notes: str = ""


class StageUpdateRequest(BaseModel):
    stage: str = Field(pattern="^(new|contacted|qualified|booked|won|lost)$")


class ReplyRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class BookingRequest(BaseModel):
    slot_start: datetime
    notes: str = ""


class FollowUpRequest(BaseModel):
    channel: str = Field(pattern="^(email|whatsapp)$", default="email")


def _serialize_lead(lead: Lead) -> dict[str, Any]:
    return {
        "id": lead.id,
        "campaign_id": lead.campaign_id,
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "source": lead.source,
        "tracking_code": lead.tracking_code,
        "stage": lead.stage,
        "score": lead.score,
        "score_explanation": lead.score_explanation,
        "consent_given": lead.consent_given,
        "opted_out": lead.opted_out,
        "notes": lead.notes,
        "created_at": lead.created_at.isoformat(),
    }


def _stop_active_followups(db: Session, workspace_id: str, lead_id: str, reason: str) -> None:
    pending = (
        db.query(FollowUp)
        .filter(
            FollowUp.workspace_id == workspace_id,
            FollowUp.lead_id == lead_id,
            FollowUp.status.in_(["pending_approval", "approved"]),
        )
        .all()
    )
    for fu in pending:
        fu.status = "stopped"
    if pending:
        db.add(
            LeadActivity(
                workspace_id=workspace_id,
                lead_id=lead_id,
                activity_type="sequence_stopped",
                summary=f"Follow-up sequence stopped: {reason}",
            )
        )


@router.get("")
def list_leads(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(Lead).filter(Lead.workspace_id == ctx.workspace.id).order_by(desc(Lead.created_at)).all()
    return [_serialize_lead(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_lead(
    body: LeadCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("leads:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    # Duplicate detection by email within workspace
    if body.email:
        dup = db.query(Lead).filter(Lead.workspace_id == ctx.workspace.id, Lead.email == body.email.lower()).first()
        if dup:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A lead with this email already exists")

    campaign_id = None
    if body.tracking_code:
        camp = db.query(Campaign).filter(Campaign.workspace_id == ctx.workspace.id, Campaign.tracking_code == body.tracking_code).first()
        campaign_id = camp.id if camp else None

    score, reasons = score_lead(
        email=str(body.email) if body.email else None,
        phone=body.phone,
        consent_given=body.consent_given,
        source=body.source,
        notes=body.notes,
        has_campaign=campaign_id is not None,
    )
    lead = Lead(
        workspace_id=ctx.workspace.id,
        campaign_id=campaign_id,
        name=body.name.strip(),
        email=str(body.email).lower() if body.email else None,
        phone=body.phone,
        source=body.source,
        tracking_code=body.tracking_code,
        stage="qualified" if score >= 70 else "new",
        score=score,
        score_explanation=reasons,
        consent_given=body.consent_given,
        notes=body.notes,
    )
    db.add(lead)
    db.flush()
    db.add(
        LeadActivity(
            workspace_id=ctx.workspace.id,
            lead_id=lead.id,
            activity_type="captured",
            summary=f"Lead captured from {lead.source} with score {lead.score}/100",
        )
    )
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="lead.created",
        resource_type="lead",
        resource_id=lead.id,
        details={"score": lead.score, "source": lead.source},
    )
    return _serialize_lead(lead)


@router.post("/public/{workspace_slug}", status_code=status.HTTP_201_CREATED)
def submit_public_lead_form(
    workspace_slug: str,
    body: PublicLeadFormRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not body.consent_given:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Consent is required to submit enquiry")

    ws = db.query(Workspace).filter(Workspace.slug == workspace_slug).first()
    if not ws:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace form not found")

    set_workspace_rls(db, ws.id)

    campaign_id = None
    if body.tracking_code:
        camp = db.query(Campaign).filter(Campaign.workspace_id == ws.id, Campaign.tracking_code == body.tracking_code).first()
        campaign_id = camp.id if camp else None

    score, reasons = score_lead(
        email=str(body.email) if body.email else None,
        phone=body.phone,
        consent_given=body.consent_given,
        source=body.source,
        notes=body.notes,
        has_campaign=campaign_id is not None,
    )
    lead = Lead(
        workspace_id=ws.id,
        campaign_id=campaign_id,
        name=body.name.strip(),
        email=str(body.email).lower() if body.email else None,
        phone=body.phone,
        source=body.source,
        tracking_code=body.tracking_code,
        stage="qualified" if score >= 70 else "new",
        score=score,
        score_explanation=reasons,
        consent_given=True,
        notes=body.notes,
    )
    db.add(lead)
    db.flush()
    db.add(
        LeadActivity(
            workspace_id=ws.id,
            lead_id=lead.id,
            activity_type="public_form_submitted",
            summary=f"Submitted public lead form ({lead.source}) — score {lead.score}/100",
        )
    )
    record_audit(
        db,
        workspace_id=ws.id,
        actor_type="system",
        actor_id="public_lead_form",
        event_type="lead.captured_public",
        resource_type="lead",
        resource_id=lead.id,
        details={"source": lead.source, "tracking_code": lead.tracking_code},
    )
    return {"id": lead.id, "message": "Thank you! Your enquiry has been received.", "score": lead.score}


@router.patch("/{lead_id}/stage")
def update_lead_stage(
    lead_id: str,
    body: StageUpdateRequest,
    ctx: WorkspaceContext = Depends(require_permission("leads:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.workspace_id == ctx.workspace.id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    lead.stage = body.stage
    db.add(
        LeadActivity(
            workspace_id=ctx.workspace.id,
            lead_id=lead.id,
            activity_type="stage_changed",
            summary=f"Stage updated to {body.stage}",
        )
    )
    db.flush()
    return _serialize_lead(lead)


@router.post("/{lead_id}/follow-up", status_code=status.HTTP_201_CREATED)
def queue_followup_sequence(
    lead_id: str,
    body: FollowUpRequest,
    ctx: WorkspaceContext = Depends(require_permission("leads:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.workspace_id == ctx.workspace.id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    if lead.opted_out:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Lead has opted out; cannot send follow-ups")

    steps = draft_followup_sequence(lead.name, lead.source, body.channel)
    created: list[dict[str, Any]] = []
    recipient = lead.email if body.channel == "email" else (lead.phone or "unknown")
    tool_name = "send_email" if body.channel == "email" else "send_whatsapp"

    for s in steps:
        gw = execute_through_gateway(
            db,
            workspace_id=ctx.workspace.id,
            agent_name="Lead Nurture Agent",
            tool_name=tool_name,
            action_type="follow_up",
            channel=body.channel,
            recipient=recipient,
            payload={"lead_id": lead.id, "subject": s["subject"], "body": s["body"]},
        )
        fu = FollowUp(
            workspace_id=ctx.workspace.id,
            lead_id=lead.id,
            channel=body.channel,
            sequence_step=int(s["step"]),
            subject=s["subject"],
            body=s["body"],
            status="pending_approval",
            approval_id=gw.approval_id,
            is_simulated=(body.channel == "whatsapp"),
        )
        db.add(fu)
        db.flush()
        created.append({"id": fu.id, "step": fu.sequence_step, "channel": fu.channel, "approval_id": fu.approval_id, "status": fu.status})

    return {"lead_id": lead.id, "follow_ups": created}


@router.post("/{lead_id}/reply")
def record_lead_reply(
    lead_id: str,
    body: ReplyRequest,
    ctx: WorkspaceContext = Depends(require_permission("leads:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.workspace_id == ctx.workspace.id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")

    if "stop" in body.message.lower() or "unsubscribe" in body.message.lower():
        lead.opted_out = True
        _stop_active_followups(db, ctx.workspace.id, lead.id, "Lead opted out")
    else:
        lead.stage = "contacted"
        _stop_active_followups(db, ctx.workspace.id, lead.id, "Lead replied")

    db.add(
        LeadActivity(
            workspace_id=ctx.workspace.id,
            lead_id=lead.id,
            activity_type="reply_received",
            summary=body.message[:300],
        )
    )
    db.flush()
    return _serialize_lead(lead)


@router.post("/{lead_id}/opt-out")
def opt_out_lead(
    lead_id: str,
    ctx: WorkspaceContext = Depends(require_permission("leads:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.workspace_id == ctx.workspace.id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    lead.opted_out = True
    _stop_active_followups(db, ctx.workspace.id, lead.id, "Manual opt-out recorded")
    db.flush()
    return _serialize_lead(lead)


@router.post("/{lead_id}/book", status_code=status.HTTP_201_CREATED)
def book_call(
    lead_id: str,
    body: BookingRequest,
    ctx: WorkspaceContext = Depends(require_permission("leads:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.workspace_id == ctx.workspace.id).first()
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    booking = Booking(
        workspace_id=ctx.workspace.id,
        lead_id=lead.id,
        slot_start=body.slot_start,
        slot_end=body.slot_start + timedelta(minutes=30),
        status="confirmed",
        notes=body.notes,
    )
    db.add(booking)
    lead.stage = "booked"
    _stop_active_followups(db, ctx.workspace.id, lead.id, "Call booked")
    db.add(
        LeadActivity(
            workspace_id=ctx.workspace.id,
            lead_id=lead.id,
            activity_type="call_booked",
            summary=f"Booked demo call for {body.slot_start.isoformat()}",
        )
    )
    db.flush()
    return {"booking_id": booking.id, "lead_id": lead.id, "stage": lead.stage, "slot_start": booking.slot_start.isoformat()}


@router.post("/follow-ups/{follow_up_id}/dispatch")
def dispatch_approved_followup(
    follow_up_id: str,
    ctx: WorkspaceContext = Depends(require_permission("leads:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    fu = db.query(FollowUp).filter(FollowUp.id == follow_up_id, FollowUp.workspace_id == ctx.workspace.id).first()
    if not fu:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Follow-up not found")
    lead = db.query(Lead).filter(Lead.id == fu.lead_id).first()
    if not lead or lead.opted_out:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Lead has opted out; dispatch blocked")
    if fu.status == "stopped":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Follow-up sequence was stopped")

    recipient = (lead.email or "unknown@example.com") if fu.channel == "email" else (lead.phone or "+910000000000")
    tool_name = "send_email" if fu.channel == "email" else "send_whatsapp"
    adapter = email_adapter if fu.channel == "email" else whatsapp_adapter

    gw = execute_through_gateway(
        db,
        workspace_id=ctx.workspace.id,
        agent_name="Lead Nurture Agent",
        tool_name=tool_name,
        action_type="follow_up",
        channel=fu.channel,
        recipient=recipient,
        payload={"lead_id": lead.id, "subject": fu.subject, "body": fu.body},
        approval_id=fu.approval_id,
        idempotency_key=f"fu-{fu.id}",
        executor=lambda: adapter.send(recipient, fu.subject, fu.body).__dict__,
    )
    if gw.status != "executed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=gw.reason or "Approval required")
    fu.status = "sent"
    fu.sent_at = datetime.now(timezone.utc)
    fu.is_simulated = bool(gw.output and gw.output.get("is_simulated"))
    db.flush()
    return {"id": fu.id, "status": fu.status, "dispatch": gw.output}
