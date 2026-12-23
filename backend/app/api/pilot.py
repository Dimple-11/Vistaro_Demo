import csv
import io
from typing import Any

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.models.core_engine import FeedbackEntry, PilotMeasurement

router = APIRouter(prefix="/pilot", tags=["Pilot Measurement"])

PILOT_TARGETS = [
    {"metric": "Weekly coordination time", "target": "~40% reduction (10 → 6 hours/week)", "status": "Target, not achieved result"},
    {"metric": "Campaign setup time", "target": "3 days → 1 day", "status": "Target, not achieved result"},
    {"metric": "End-to-end campaign completion", "target": "At least 10 of 12 pilot users", "status": "Target, not achieved result"},
    {"metric": "Target pricing", "target": "About ₹1,500 per month", "status": "Target, not achieved result"},
]


class PilotMeasurementRequest(BaseModel):
    phase: str = Field(pattern="^(baseline|followup)$", default="baseline")
    coordination_hours_per_week: float = Field(ge=0)
    campaign_setup_days: float = Field(ge=0)
    monthly_tool_spend_inr: float = Field(ge=0)
    campaign_completed: bool = False
    notes: str = ""


class FeedbackRequest(BaseModel):
    entry_type: str = Field(pattern="^(feedback|interview)$", default="feedback")
    rating: int = Field(ge=1, le=5, default=5)
    summary: str = Field(min_length=3, max_length=2000)


@router.get("/dashboard")
def get_pilot_dashboard(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    measurements = (
        db.query(PilotMeasurement)
        .filter(PilotMeasurement.workspace_id == ctx.workspace.id)
        .order_by(desc(PilotMeasurement.created_at))
        .all()
    )
    feedback = (
        db.query(FeedbackEntry)
        .filter(FeedbackEntry.workspace_id == ctx.workspace.id)
        .order_by(desc(FeedbackEntry.created_at))
        .all()
    )
    return {
        "targets_note": "The benchmarks below are prototype pilot targets, NOT achieved results.",
        "targets": PILOT_TARGETS,
        "measurements": [
            {
                "id": m.id,
                "phase": m.phase,
                "coordination_hours_per_week": m.coordination_hours_per_week,
                "campaign_setup_days": m.campaign_setup_days,
                "monthly_tool_spend_inr": m.monthly_tool_spend_inr,
                "campaign_completed": m.campaign_completed,
                "notes": m.notes,
                "created_at": m.created_at.isoformat(),
            }
            for m in measurements
        ],
        "feedback": [
            {
                "id": f.id,
                "entry_type": f.entry_type,
                "rating": f.rating,
                "summary": f.summary,
                "created_at": f.created_at.isoformat(),
            }
            for f in feedback
        ],
    }


@router.post("/measurements", status_code=status.HTTP_201_CREATED)
def record_measurement(
    body: PilotMeasurementRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    m = PilotMeasurement(workspace_id=ctx.workspace.id, **body.model_dump())
    db.add(m)
    db.flush()
    return {"id": m.id, "phase": m.phase}


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def record_feedback(
    body: FeedbackRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    f = FeedbackEntry(
        workspace_id=ctx.workspace.id,
        entry_type=body.entry_type,
        rating=body.rating,
        summary=body.summary,
        submitted_by=ctx.user.id,
    )
    db.add(f)
    db.flush()
    return {"id": f.id, "entry_type": f.entry_type, "rating": f.rating}


@router.get("/export.csv")
def export_pilot_csv(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    rows = (
        db.query(PilotMeasurement)
        .filter(PilotMeasurement.workspace_id == ctx.workspace.id)
        .order_by(PilotMeasurement.created_at.asc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["phase", "coordination_hours_per_week", "campaign_setup_days", "monthly_tool_spend_inr", "campaign_completed", "notes", "created_at"])
    for r in rows:
        writer.writerow([r.phase, r.coordination_hours_per_week, r.campaign_setup_days, r.monthly_tool_spend_inr, r.campaign_completed, r.notes, r.created_at.isoformat()])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=vistaro_pilot_metrics.csv"},
    )
