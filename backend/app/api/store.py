from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc, text
from sqlalchemy.orm import Session

from app.agents.p1_agents import answer_support_question
from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db, set_workspace_rls
from app.gateway.tools import execute_through_gateway, record_audit
from app.models.core_engine import Lead
from app.models.p1 import FaqEntry, InventoryMovement, Order, OrderItem, Product, SupportConversation

router = APIRouter(prefix="/store", tags=["Store Manager & Support"])


class ProductCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    sku: str = Field(min_length=1, max_length=64)
    category: str = "course"
    price_inr: float = Field(ge=0)
    stock_qty: int = Field(ge=0, default=20)
    low_stock_threshold: int = Field(ge=1, default=5)
    description: str = ""


class OrderCreateRequest(BaseModel):
    product_id: str
    quantity: int = Field(ge=1, default=1)
    buyer_name: str
    buyer_email: EmailStr
    lead_id: str | None = None
    campaign_id: str | None = None


class FaqCreateRequest(BaseModel):
    question: str = Field(min_length=3)
    answer: str = Field(min_length=3)


class SupportAskRequest(BaseModel):
    visitor_name: str = "Visitor"
    visitor_email: EmailStr | None = None
    verified_email: bool = False
    question: str = Field(min_length=2, max_length=1000)


class StorePublicationRequest(BaseModel):
    is_published: bool


class PublicStoreOrderRequest(BaseModel):
    product_id: UUID
    quantity: int = Field(ge=1, le=20)
    buyer_name: str = Field(min_length=2, max_length=255)
    buyer_email: EmailStr


def _lookup_published_store(db: Session, workspace_slug: str) -> Any:
    store = db.execute(
        text(
            "SELECT workspace_id, store_name, store_slug "
            "FROM lookup_published_store(:workspace_slug)"
        ),
        {"workspace_slug": workspace_slug},
    ).mappings().first()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found or unpublished")
    return store


@router.get("/products")
def list_products(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(Product).filter(Product.workspace_id == ctx.workspace.id).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "sku": p.sku,
            "category": p.category,
            "price_inr": float(p.price_inr),
            "stock_qty": p.stock_qty,
            "low_stock_threshold": p.low_stock_threshold,
            "low_stock_alert": p.stock_qty <= p.low_stock_threshold,
            "description": p.description,
        }
        for p in rows
    ]


@router.post("/products", status_code=status.HTTP_201_CREATED)
def create_product(
    body: ProductCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("store:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    p = Product(workspace_id=ctx.workspace.id, **body.model_dump())
    db.add(p)
    db.flush()
    return {"id": p.id, "name": p.name, "stock_qty": p.stock_qty, "price_inr": float(p.price_inr)}


@router.get("/publication")
def get_store_publication(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
) -> dict[str, bool]:
    return {"is_published": ctx.workspace.store_published}


@router.put("/publication")
def update_store_publication(
    body: StorePublicationRequest,
    ctx: WorkspaceContext = Depends(require_permission("store:write")),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    if body.is_published and not db.query(Product.id).filter(Product.workspace_id == ctx.workspace.id).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Add at least one product before publishing")
    ctx.workspace.store_published = body.is_published
    return {"is_published": ctx.workspace.store_published}


@router.get("/public/{workspace_slug}")
def get_public_store(
    workspace_slug: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    store = _lookup_published_store(db, workspace_slug)
    set_workspace_rls(db, store["workspace_id"])
    products = (
        db.query(Product)
        .filter(Product.workspace_id == store["workspace_id"])
        .order_by(Product.name.asc())
        .all()
    )
    return {
        "name": store["store_name"],
        "slug": store["store_slug"],
        "products": [
            {
                "id": product.id,
                "name": product.name,
                "category": product.category,
                "price_inr": float(product.price_inr),
                "stock_qty": product.stock_qty,
                "description": product.description,
            }
            for product in products
        ],
    }


@router.post("/public/{workspace_slug}/orders", status_code=status.HTTP_201_CREATED)
def create_public_store_order(
    workspace_slug: str,
    body: PublicStoreOrderRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    store = _lookup_published_store(db, workspace_slug)
    workspace_id = str(store["workspace_id"])
    set_workspace_rls(db, workspace_id)
    product = (
        db.query(Product)
        .filter(Product.id == str(body.product_id), Product.workspace_id == workspace_id)
        .with_for_update()
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if product.stock_qty < body.quantity:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Not enough stock available")

    buyer_name = body.buyer_name.strip()
    if len(buyer_name) < 2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Name must contain at least 2 characters")

    product.stock_qty -= body.quantity
    total = float(product.price_inr) * body.quantity
    order = Order(
        workspace_id=workspace_id,
        order_number=f"ORD-{uuid4().hex[:6].upper()}",
        buyer_name=buyer_name,
        buyer_email=str(body.buyer_email).lower(),
        total_inr=total,
        status="demo_order",
        is_simulated=True,
    )
    db.add(order)
    db.flush()
    db.add(
        OrderItem(
            workspace_id=workspace_id,
            order_id=order.id,
            product_id=product.id,
            quantity=body.quantity,
            unit_price_inr=product.price_inr,
        )
    )
    db.add(
        InventoryMovement(
            workspace_id=workspace_id,
            product_id=product.id,
            delta=-body.quantity,
            reason=f"Demo store order {order.order_number}",
        )
    )
    record_audit(
        db,
        workspace_id=workspace_id,
        actor_type="system",
        actor_id="public_store",
        event_type="store.public_order_recorded",
        resource_type="order",
        resource_id=order.id,
        details={"total_inr": total, "product_id": product.id, "quantity": body.quantity},
    )
    return {
        "order_number": order.order_number,
        "total_inr": total,
        "remaining_stock": product.stock_qty,
        "is_simulated": True,
        "message": "Demo order recorded. No payment was processed.",
    }


@router.get("/orders")
def list_orders(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(Order).filter(Order.workspace_id == ctx.workspace.id).order_by(desc(Order.created_at)).all()
    return [
        {
            "id": o.id,
            "order_number": o.order_number,
            "buyer_name": o.buyer_name,
            "buyer_email": o.buyer_email,
            "total_inr": float(o.total_inr),
            "status": o.status,
            "lead_id": o.lead_id,
            "campaign_id": o.campaign_id,
            "is_simulated": o.is_simulated,
            "created_at": o.created_at.isoformat(),
        }
        for o in rows
    ]


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def record_order(
    body: OrderCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("store:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    product = db.query(Product).filter(Product.id == body.product_id, Product.workspace_id == ctx.workspace.id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if product.stock_qty < body.quantity:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Insufficient stock/seats")

    product.stock_qty -= body.quantity
    total = float(product.price_inr) * body.quantity
    order = Order(
        workspace_id=ctx.workspace.id,
        order_number=f"ORD-{uuid4().hex[:6].upper()}",
        lead_id=body.lead_id,
        campaign_id=body.campaign_id,
        buyer_name=body.buyer_name,
        buyer_email=str(body.buyer_email).lower(),
        total_inr=total,
        status="confirmed",
        is_simulated=True,
    )
    db.add(order)
    db.flush()
    db.add(OrderItem(workspace_id=ctx.workspace.id, order_id=order.id, product_id=product.id, quantity=body.quantity, unit_price_inr=product.price_inr))
    db.add(InventoryMovement(workspace_id=ctx.workspace.id, product_id=product.id, delta=-body.quantity, reason=f"Order {order.order_number}"))
    if body.lead_id:
        lead = db.query(Lead).filter(Lead.id == body.lead_id, Lead.workspace_id == ctx.workspace.id).first()
        if lead:
            lead.stage = "won"
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="order.recorded",
        resource_type="order",
        resource_id=order.id,
        details={"total_inr": total, "campaign_id": body.campaign_id, "remaining_stock": product.stock_qty},
    )
    return {"id": order.id, "order_number": order.order_number, "total_inr": total, "remaining_stock": product.stock_qty, "is_simulated": True}


@router.get("/faqs")
def list_faqs(
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(FaqEntry).filter(FaqEntry.workspace_id == ctx.workspace.id).all()
    return [{"id": f.id, "question": f.question, "answer": f.answer, "is_approved": f.is_approved} for f in rows]


@router.post("/faqs", status_code=status.HTTP_201_CREATED)
def create_faq(
    body: FaqCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("store:write")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    faq = FaqEntry(workspace_id=ctx.workspace.id, question=body.question.strip(), answer=body.answer.strip(), is_approved=True)
    db.add(faq)
    db.flush()
    return {"id": faq.id, "question": faq.question, "answer": faq.answer}


@router.post("/support/ask", status_code=status.HTTP_201_CREATED)
def ask_support_agent(
    body: SupportAskRequest,
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    faqs = [
        {"question": f.question, "answer": f.answer}
        for f in db.query(FaqEntry).filter(FaqEntry.workspace_id == ctx.workspace.id, FaqEntry.is_approved.is_(True)).all()
    ]
    verified_orders: list[dict[str, Any]] = []
    if body.verified_email and body.visitor_email:
        rows = (
            db.query(Order)
            .filter(Order.workspace_id == ctx.workspace.id, Order.buyer_email == str(body.visitor_email).lower())
            .order_by(desc(Order.created_at))
            .all()
        )
        verified_orders = [{"order_number": o.order_number, "status": o.status, "total_inr": float(o.total_inr)} for o in rows]

    resp = answer_support_question(
        question=body.question,
        faqs=faqs,
        verified_orders=verified_orders,
        is_verified_buyer=body.verified_email,
    )

    approval_id = None
    if resp["needs_owner_approval"]:
        gw = execute_through_gateway(
            db,
            workspace_id=ctx.workspace.id,
            agent_name="Customer Support Agent",
            tool_name="send_support_reply",
            action_type="support_reply",
            channel="chat",
            recipient=str(body.visitor_email) if body.visitor_email else body.visitor_name,
            payload={"question": body.question, "suggested_reply": ""},
        )
        approval_id = gw.approval_id

    conv = SupportConversation(
        workspace_id=ctx.workspace.id,
        visitor_name=body.visitor_name,
        visitor_email=str(body.visitor_email) if body.visitor_email else None,
        question=body.question,
        answer=resp["answer"],
        status=resp["status"],
        approval_id=approval_id,
        is_ai_disclosed=True,
    )
    db.add(conv)
    db.flush()
    return {
        "id": conv.id,
        "answer": conv.answer,
        "status": conv.status,
        "approval_id": approval_id,
        "is_ai_disclosed": True,
    }
