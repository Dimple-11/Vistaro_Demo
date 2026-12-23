"""Shared business memory service with embedding-based similarity search."""
from __future__ import annotations

import math

from sqlalchemy.orm import Session

from app.gateway.llm import llm_gateway
from app.models.foundation import BusinessMemory


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def add_memory(
    db: Session,
    *,
    workspace_id: str,
    title: str,
    content: str,
    category: str = "general",
    source: str = "owner",
) -> BusinessMemory:
    vec = llm_gateway.embed(db=db, workspace_id=workspace_id, text=f"{title}\n{content}")
    item = BusinessMemory(
        workspace_id=workspace_id,
        title=title.strip(),
        category=category.strip() or "general",
        content=content.strip(),
        source=source,
        embedding=vec,
    )
    db.add(item)
    db.flush()
    return item


def search_memory(
    db: Session,
    *,
    workspace_id: str,
    query: str,
    top_k: int = 5,
) -> list[tuple[BusinessMemory, float]]:
    q_vec = llm_gateway.embed(db=db, workspace_id=workspace_id, text=query)
    items = db.query(BusinessMemory).filter(BusinessMemory.workspace_id == workspace_id).all()
    scored: list[tuple[BusinessMemory, float]] = []
    for item in items:
        if item.embedding is not None:
            score = _cosine_similarity(q_vec, list(item.embedding))
        else:
            score = 0.0
        scored.append((item, round(score, 4)))
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored[:top_k]
