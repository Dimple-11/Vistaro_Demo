from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.agents.p1_agents import build_weekly_summary
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.gateway.tools import execute_through_gateway
from app.models.core_engine import Lead
from app.models.p1 import Competitor, CompetitorSnapshot, Invoice, Order, Product, Reminder, WeeklySummary

router = APIRouter(prefix="/ops", tags=["Business Ops & Competitor Watch"])


class CompetitorSnapshotRequest(BaseModel):
    competitor_name: str
    website: str = ""
    price_inr: float = Field(ge=0)
    campaign_note: str = ""
    source_url: str = "manual"


class InvoiceCreateRequest(BaseModel):
    customer_name: str
    customer_email: EmailStr
    amount_inr: float = Field(gt=0)
    due_date: datetime
    status: str = Field(pattern="^(unpaid|paid|overdue)$", default="unpaid")


@router.post("/competitors/snapshot", status_code=status.HTTP_201_CREATED)
def record_competitor_snapshot(
    body: CompetitorSnapshotRequest,
    ctx: WorkspaceContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    comp = (
        db.query(Competitor)
        .filter(Competitor.workspace_id == ctx.workspace.id, Competitor.name == body.competitor_name.strip())
        .first()
    )
    if not comp:
        comp = Competitor(
            workspace_id=ctx.workspace.id,
            name=body.competitor_name.strip(),
            website=body.website,
            last_price_inr=body.price_inr,
        )
        db.add(comp)
        db.flush()
        price_changed = False
    else:
        price_changed = comp.last_price_inr is not None and float(comp.last_price_inr) != body.price_inr
        comp.last_price_inr = body.price_inr

    muse_idea = (
        f"Highlight your live doubt-solving value compared to {comp.name}'s updated pricing (₹{body.price_inr})."
        if price_changed
        else f"Share student outcomes and transparent pricing alongside {comp.name}'s market position."
    )
    snap = CompetitorSnapshot(
        workspace_id=ctx.workspace.id,
        competitor_id=comp.id,
        price_inr=body.price_inr,
        campaign_note=body.campaign_note,
        source_url=body.source_url,
        price_changed=price_changed,
        muse_idea=muse_idea,
    )
    db.add(snap)
    db.flush()
    return {
        "competitor": comp.name,
        "price_inr": body.price_inr,
        "price_changed": price_changed,
        "muse_idea": muse_idea,
        "dream_idea": muse_idea,
    }


@router.get("/competitors")
def list_competitors(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    comps = db.query(Competitor).filter(Competitor.workspace_id == ctx.workspace.id).all()
    out = []
    for c in comps:
        snaps = db.query(CompetitorSnapshot).filter(CompetitorSnapshot.competitor_id == c.id).order_by(desc(CompetitorSnapshot.captured_at)).limit(5).all()
        out.append(
            {
                "id": c.id,
                "name": c.name,
                "last_price_inr": float(c.last_price_inr) if c.last_price_inr is not None else None,
                "snapshots": [
                    {
                        "price_inr": float(s.price_inr) if s.price_inr is not None else None,
                        "price_changed": s.price_changed,
                        "muse_idea": s.muse_idea,
                        "dream_idea": s.muse_idea,
                        "captured_at": s.captured_at.isoformat(),
                    }
                    for s in snaps
                ],
            }
        )
    return out


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
def create_invoice(
    body: InvoiceCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("store:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inv = Invoice(
        workspace_id=ctx.workspace.id,
        invoice_number=f"INV-{uuid4().hex[:6].upper()}",
        customer_name=body.customer_name,
        customer_email=str(body.customer_email).lower(),
        amount_inr=body.amount_inr,
        due_date=body.due_date,
        status=body.status,
    )
    db.add(inv)
    db.flush()
    return {"id": inv.id, "invoice_number": inv.invoice_number, "status": inv.status, "amount_inr": float(inv.amount_inr)}


@router.post("/invoices/{invoice_id}/remind", status_code=status.HTTP_201_CREATED)
def draft_payment_reminder(
    invoice_id: str,
    ctx: WorkspaceContext = Depends(require_permission("store:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.workspace_id == ctx.workspace.id).first()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    msg = f"Friendly reminder: invoice {inv.invoice_number} for ₹{inv.amount_inr} is currently {inv.status}."
    gw = execute_through_gateway(
        db,
        workspace_id=ctx.workspace.id,
        agent_name="Business Ops Agent",
        tool_name="send_payment_reminder",
        action_type="payment_reminder",
        channel="email",
        recipient=inv.customer_email,
        payload={"invoice_id": inv.id, "body": msg},
    )
    rem = Reminder(workspace_id=ctx.workspace.id, invoice_id=inv.id, message_body=msg, approval_id=gw.approval_id, status="pending_approval")
    db.add(rem)
    db.flush()
    return {"reminder_id": rem.id, "approval_id": gw.approval_id, "status": rem.status}


@router.get("/weekly-summary")
def get_weekly_summary(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    low_stock = db.query(Product).filter(Product.workspace_id == ctx.workspace.id, Product.stock_qty <= Product.low_stock_threshold).count()
    overdue = db.query(Invoice).filter(Invoice.workspace_id == ctx.workspace.id, Invoice.status == "overdue").count()
    leads_count = db.query(Lead).filter(Lead.workspace_id == ctx.workspace.id).count()
    orders_count = db.query(Order).filter(Order.workspace_id == ctx.workspace.id).count()
    data = build_weekly_summary(
        low_stock_count=low_stock,
        overdue_invoices_count=overdue,
        new_leads_count=leads_count,
        orders_count=orders_count,
    )
    ws = WeeklySummary(workspace_id=ctx.workspace.id, **data)
    db.add(ws)
    db.flush()
    return {"id": ws.id, "generated_at": datetime.now(timezone.utc).isoformat(), **data}
