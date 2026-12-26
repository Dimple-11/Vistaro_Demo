from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.p1_agents import evaluate_experiment, forecast_performance
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.models.p1 import Experiment, ExperimentVariant, Forecast, SocialMetric

router = APIRouter(tags=["Pulse"])


class ForecastRequest(BaseModel):
    platform: str = "instagram"
    content_item_id: str | None = None


class ExperimentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    hypothesis: str = ""
    variant_a_hook: str
    variant_b_hook: str
    variant_a_impressions: int = 0
    variant_a_conversions: int = 0
    variant_b_impressions: int = 0
    variant_b_conversions: int = 0


@router.get("/pulse/metrics")
@router.get("/engagement/metrics", include_in_schema=False)
def list_metrics(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(SocialMetric)
        .filter(SocialMetric.workspace_id == ctx.workspace.id)
        .order_by(SocialMetric.metric_date.asc())
        .all()
    )
    return [
        {
            "date": r.metric_date.date().isoformat(),
            "platform": r.platform,
            "format": r.content_format,
            "reach": r.reach,
            "engagements": r.engagements,
            "clicks": r.clicks,
            "conversions": r.conversions,
            "is_simulated": r.is_simulated,
        }
        for r in rows
    ]


@router.post("/pulse/forecast", status_code=status.HTTP_201_CREATED)
@router.post("/engagement/forecast", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_forecast(
    body: ForecastRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        db.query(SocialMetric)
        .filter(SocialMetric.workspace_id == ctx.workspace.id, SocialMetric.platform == body.platform)
        .all()
    )
    result = forecast_performance([r.reach for r in rows], [r.conversions for r in rows])
    f = Forecast(workspace_id=ctx.workspace.id, content_item_id=body.content_item_id, platform=body.platform, **result)
    db.add(f)
    db.flush()
    return {"id": f.id, "platform": f.platform, **result}


@router.get("/pulse/experiments")
@router.get("/engagement/experiments", include_in_schema=False)
def list_experiments(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    exps = db.query(Experiment).filter(Experiment.workspace_id == ctx.workspace.id).order_by(desc(Experiment.created_at)).all()
    out = []
    for e in exps:
        vars_ = db.query(ExperimentVariant).filter(ExperimentVariant.experiment_id == e.id).all()
        out.append(
            {
                "id": e.id,
                "name": e.name,
                "hypothesis": e.hypothesis,
                "status": e.status,
                "winner_label": e.winner_label,
                "is_simulated": e.is_simulated,
                "variants": [
                    {"label": v.label, "hook_text": v.hook_text, "impressions": v.impressions, "conversions": v.conversions}
                    for v in vars_
                ],
            }
        )
    return out


@router.post("/pulse/experiments", status_code=status.HTTP_201_CREATED)
@router.post("/engagement/experiments", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_and_evaluate_experiment(
    body: ExperimentCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    variants_data = [
        {"label": "Variant A", "hook_text": body.variant_a_hook, "impressions": body.variant_a_impressions, "conversions": body.variant_a_conversions},
        {"label": "Variant B", "hook_text": body.variant_b_hook, "impressions": body.variant_b_impressions, "conversions": body.variant_b_conversions},
    ]
    eval_res = evaluate_experiment(variants_data)
    exp = Experiment(
        workspace_id=ctx.workspace.id,
        name=body.name,
        hypothesis=body.hypothesis,
        status=eval_res["status"],
        winner_label=eval_res["winner_label"],
        is_simulated=True,
    )
    db.add(exp)
    db.flush()
    for vd in variants_data:
        db.add(ExperimentVariant(workspace_id=ctx.workspace.id, experiment_id=exp.id, **vd))
    db.flush()
    return {"id": exp.id, "status": exp.status, "winner_label": exp.winner_label, "reason": eval_res["reason"], "is_simulated": True}
