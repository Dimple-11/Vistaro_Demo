from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, require_permission
from app.core.database import get_db
from app.gateway.llm import llm_gateway
from app.gateway.tools import record_audit
from app.models.foundation import BusinessMemory
from app.schemas.core_engine import MemoryCreateRequest, MemoryResponse, MemoryUpdateRequest
from app.services.memory import add_memory, search_memory

router = APIRouter(prefix="/memory", tags=["Business Memory"])


@router.get("", response_model=list[MemoryResponse])
def list_memories(
    q: str | None = Query(default=None),
    ctx: WorkspaceContext = Depends(require_permission("workspace:read")),
    db: Session = Depends(get_db),
) -> list[MemoryResponse]:
    if q and q.strip():
        results = search_memory(db, workspace_id=ctx.workspace.id, query=q.strip(), top_k=10)
        out: list[MemoryResponse] = []
        for item, score in results:
            m = MemoryResponse.model_validate(item)
            m.similarity = score
            out.append(m)
        return out

    rows = (
        db.query(BusinessMemory)
        .filter(BusinessMemory.workspace_id == ctx.workspace.id)
        .order_by(desc(BusinessMemory.updated_at))
        .all()
    )
    return [MemoryResponse.model_validate(r) for r in rows]


@router.post("", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
def create_memory_entry(
    body: MemoryCreateRequest,
    ctx: WorkspaceContext = Depends(require_permission("goals:write")),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    item = add_memory(
        db,
        workspace_id=ctx.workspace.id,
        title=body.title,
        content=body.content,
        category=body.category,
        source="owner",
    )
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="memory.created",
        resource_type="business_memory",
        resource_id=item.id,
        details={"title": item.title},
    )
    return MemoryResponse.model_validate(item)


@router.patch("/{memory_id}", response_model=MemoryResponse)
def update_memory_entry(
    memory_id: str,
    body: MemoryUpdateRequest,
    ctx: WorkspaceContext = Depends(require_permission("goals:write")),
    db: Session = Depends(get_db),
) -> MemoryResponse:
    item = (
        db.query(BusinessMemory)
        .filter(BusinessMemory.id == memory_id, BusinessMemory.workspace_id == ctx.workspace.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory entry not found")
    if body.title is not None:
        item.title = body.title.strip()
    if body.category is not None:
        item.category = body.category.strip()
    if body.content is not None:
        item.content = body.content.strip()
    item.embedding = llm_gateway.embed(db=db, workspace_id=ctx.workspace.id, text=f"{item.title}\n{item.content}")
    db.flush()
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="memory.updated",
        resource_type="business_memory",
        resource_id=item.id,
    )
    return MemoryResponse.model_validate(item)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory_entry(
    memory_id: str,
    ctx: WorkspaceContext = Depends(require_permission("goals:write")),
    db: Session = Depends(get_db),
) -> None:
    item = (
        db.query(BusinessMemory)
        .filter(BusinessMemory.id == memory_id, BusinessMemory.workspace_id == ctx.workspace.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory entry not found")
    db.delete(item)
    record_audit(
        db,
        workspace_id=ctx.workspace.id,
        actor_type="user",
        actor_id=ctx.user.id,
        event_type="memory.deleted",
        resource_type="business_memory",
        resource_id=memory_id,
    )
