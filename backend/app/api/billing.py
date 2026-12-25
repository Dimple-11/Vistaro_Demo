from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_permission
from app.core.credits import DEMO_PACKAGES, add_demo_package, lock_workspace_credits
from app.core.database import get_db
from app.models.foundation import CreditTransaction, UsageRecord

router = APIRouter(prefix="/billing", tags=["Demo Billing & AI Usage"])


@router.get("/overview")
def get_billing_overview(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    tokens_used_this_month = (
        db.query(func.coalesce(func.sum(UsageRecord.total_tokens), 0))
        .filter(
            UsageRecord.workspace_id == ctx.workspace.id,
            UsageRecord.created_at >= month_start,
        )
        .scalar()
    )
    credits_added = (
        db.query(func.coalesce(func.sum(CreditTransaction.token_delta), 0))
        .filter(
            CreditTransaction.workspace_id == ctx.workspace.id,
            CreditTransaction.token_delta > 0,
        )
        .scalar()
    )
    credits_consumed = (
        db.query(func.coalesce(func.sum(-CreditTransaction.token_delta), 0))
        .filter(
            CreditTransaction.workspace_id == ctx.workspace.id,
            CreditTransaction.token_delta < 0,
        )
        .scalar()
    )
    transactions = (
        db.query(CreditTransaction)
        .filter(CreditTransaction.workspace_id == ctx.workspace.id)
        .order_by(desc(CreditTransaction.created_at))
        .limit(10)
        .all()
    )
    usage_records = (
        db.query(UsageRecord)
        .filter(UsageRecord.workspace_id == ctx.workspace.id)
        .order_by(desc(UsageRecord.created_at))
        .limit(10)
        .all()
    )
    current_plan = DEMO_PACKAGES.get(ctx.workspace.credit_plan)
    return {
        "plan": {
            "code": ctx.workspace.credit_plan,
            "name": current_plan["name"] if current_plan else "Free",
        },
        "token_balance": ctx.workspace.token_balance,
        "tokens_used_this_month": int(tokens_used_this_month or 0),
        "credits_added_total": int(credits_added or 0),
        "credits_consumed_total": int(credits_consumed or 0),
        "packages": [
            {
                "code": code,
                "name": package["name"],
                "tokens": package["tokens"],
                "demo_price_inr": package["demo_price_inr"],
                "description": package["description"],
            }
            for code, package in DEMO_PACKAGES.items()
        ],
        "transactions": [
            {
                "id": transaction.id,
                "transaction_type": transaction.transaction_type,
                "token_delta": transaction.token_delta,
                "balance_after": transaction.balance_after,
                "package_code": transaction.package_code,
                "description": transaction.description,
                "created_at": transaction.created_at.isoformat(),
            }
            for transaction in transactions
        ],
        "usage_records": [
            {
                "id": record.id,
                "provider": record.provider,
                "model": record.model,
                "operation": record.operation,
                "total_tokens": record.total_tokens,
                "is_simulated": record.is_simulated,
                "created_at": record.created_at.isoformat(),
            }
            for record in usage_records
        ],
    }


@router.post("/packages/{package_code}/purchase")
def purchase_demo_package(
    package_code: str,
    ctx: WorkspaceContext = Depends(require_permission("billing:manage")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    workspace = lock_workspace_credits(db, ctx.workspace.id, require_balance=False)
    add_demo_package(db, workspace, package_code)
    return {
        "plan": workspace.credit_plan,
        "token_balance": workspace.token_balance,
        "simulated": True,
        "message": "Demo package added. No payment was collected.",
    }
