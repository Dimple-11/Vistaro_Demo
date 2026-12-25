from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.models.core_engine import Campaign, ContentItem, Goal, Lead, VisibilityRun
from app.models.foundation import Approval
from app.models.p1 import Competitor, Experiment, Order, Product, SocialMetric

router = APIRouter(prefix="/dashboard", tags=["Workspace Dashboard"])


@router.get("/overview")
def get_dashboard_overview(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    workspace_id = ctx.workspace.id

    def count(query: Any) -> int:
        return int(query.count())

    goals = db.query(Goal.id).filter(
        Goal.workspace_id == workspace_id,
        Goal.status.in_(["planned", "active"]),
    )
    leads = db.query(Lead.id).filter(Lead.workspace_id == workspace_id)
    products = db.query(Product.id).filter(Product.workspace_id == workspace_id)
    orders = db.query(Order.id).filter(Order.workspace_id == workspace_id)
    low_stock = db.query(Product.id).filter(
        Product.workspace_id == workspace_id,
        Product.stock_qty <= Product.low_stock_threshold,
    )
    campaigns = db.query(Campaign.id).filter(Campaign.workspace_id == workspace_id)
    content = db.query(ContentItem.id).filter(ContentItem.workspace_id == workspace_id)
    competitors = db.query(Competitor.id).filter(Competitor.workspace_id == workspace_id)
    visibility_runs = db.query(VisibilityRun.id).filter(VisibilityRun.workspace_id == workspace_id)
    experiments = db.query(Experiment.id).filter(Experiment.workspace_id == workspace_id)
    pending_approvals = db.query(Approval.id).filter(
        Approval.workspace_id == workspace_id,
        Approval.status == "pending",
    )
    reach = (
        db.query(func.coalesce(func.sum(SocialMetric.reach), 0))
        .filter(SocialMetric.workspace_id == workspace_id)
        .scalar()
    )
    order_value = (
        db.query(func.coalesce(func.sum(Order.total_inr), 0))
        .filter(Order.workspace_id == workspace_id)
        .scalar()
    )
    lead_count = count(leads)
    order_count = count(orders)

    return {
        "workspace_name": ctx.workspace.name,
        "products": [
            {
                "key": "orbit",
                "label": "Orbit",
                "metric": count(goals),
                "metric_label": "active goals",
                "route": "/app/orbit",
            },
            {
                "key": "lens",
                "label": "Lens",
                "metric": count(competitors),
                "metric_label": "competitors tracked",
                "secondary_metric": count(visibility_runs),
                "secondary_label": "visibility runs",
                "route": "/app/lens",
            },
            {
                "key": "dream",
                "label": "Dream",
                "metric": count(campaigns),
                "metric_label": "campaigns",
                "secondary_metric": count(content),
                "secondary_label": "content items",
                "route": "/app/dream",
            },
            {
                "key": "lead_master",
                "label": "Lead Master",
                "metric": lead_count,
                "metric_label": "leads captured",
                "route": "/app/leads",
            },
            {
                "key": "store_manager",
                "label": "Store Manager",
                "metric": order_count,
                "metric_label": "recorded orders",
                "secondary_metric": count(products),
                "secondary_label": "products",
                "total_value_inr": float(order_value or 0),
                "low_stock_count": count(low_stock),
                "route": "/app/store",
            },
            {
                "key": "engagement",
                "label": "Engagement Tracking",
                "metric": int(reach or 0),
                "metric_label": "tracked reach",
                "secondary_metric": count(experiments),
                "secondary_label": "experiments",
                "route": "/app/engagement",
            },
            {
                "key": "sentinel",
                "label": "Sentinel",
                "metric": count(pending_approvals),
                "metric_label": "pending approvals",
                "route": "/app/sentinel",
            },
        ],
        "funnel": {
            "leads": lead_count,
            "orders": order_count,
            "conversion_percent": round(order_count * 100 / lead_count, 1) if lead_count else 0,
        },
    }
