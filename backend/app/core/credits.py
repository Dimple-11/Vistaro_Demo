from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.foundation import CreditTransaction, Workspace

DEMO_PACKAGES = {
    "starter": {
        "name": "Starter",
        "tokens": 100_000,
        "demo_price_inr": 499,
        "rank": 1,
        "description": "For trying Vistaro AI tools",
    },
    "growth": {
        "name": "Growth",
        "tokens": 500_000,
        "demo_price_inr": 1_499,
        "rank": 2,
        "description": "For regular content and business workflows",
    },
    "scale": {
        "name": "Scale",
        "tokens": 1_000_000,
        "demo_price_inr": 2_999,
        "rank": 3,
        "description": "For high-volume workspace usage",
    },
}

INITIAL_DEMO_TOKENS = 25_000


def initialize_demo_credits(db: Session, workspace: Workspace) -> None:
    workspace.credit_plan = "free"
    workspace.token_balance = INITIAL_DEMO_TOKENS
    db.add(
        CreditTransaction(
            workspace_id=workspace.id,
            transaction_type="grant",
            token_delta=INITIAL_DEMO_TOKENS,
            balance_after=INITIAL_DEMO_TOKENS,
            package_code="free",
            description="Initial free demo token balance",
        )
    )
    db.flush()


def lock_workspace_credits(
    db: Session,
    workspace_id: str,
    *,
    require_balance: bool = True,
) -> Workspace:
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if not workspace:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    if require_balance and workspace.token_balance <= 0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="No demo AI tokens remain. Add a demo package to continue.",
        )
    return workspace


def record_token_usage(
    db: Session,
    workspace: Workspace,
    tokens: int,
    *,
    operation: str,
) -> int:
    charged_tokens = min(max(tokens, 0), workspace.token_balance)
    if charged_tokens == 0:
        return 0

    workspace.token_balance -= charged_tokens
    db.add(
        CreditTransaction(
            workspace_id=workspace.id,
            transaction_type="usage",
            token_delta=-charged_tokens,
            balance_after=workspace.token_balance,
            description=f"AI {operation} usage",
        )
    )
    db.flush()
    return charged_tokens


def add_demo_package(db: Session, workspace: Workspace, package_code: str) -> None:
    package = DEMO_PACKAGES.get(package_code)
    if not package:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo package not found")

    workspace.token_balance += package["tokens"]
    current_plan = DEMO_PACKAGES.get(workspace.credit_plan)
    if not current_plan or package["rank"] > current_plan["rank"]:
        workspace.credit_plan = package_code
    db.add(
        CreditTransaction(
            workspace_id=workspace.id,
            transaction_type="grant",
            token_delta=package["tokens"],
            balance_after=workspace.token_balance,
            package_code=package_code,
            description=f"{package['name']} demo package added (no payment)",
        )
    )
    db.flush()
