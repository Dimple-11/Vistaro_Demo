"""Transactional outbox helper for Muse <-> Vistaro ecosystem domain events."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.muse_foundation import DomainEvent

SUPPORTED_EVENTS = {
    "content.drafted",
    "content.approved",
    "content.published",
    "content.failed",
    "video.render_completed",
    "brand.voice.updated",
    "goal.assigned",
}


def emit_event(
    db: Session,
    *,
    workspace_id: str,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> DomainEvent:
    """Persist an outbox event within the caller's DB transaction (idempotent)."""
    if idempotency_key:
        existing = (
            db.query(DomainEvent)
            .filter(DomainEvent.workspace_id == workspace_id, DomainEvent.idempotency_key == idempotency_key)
            .first()
        )
        if existing:
            return existing

    event = DomainEvent(
        workspace_id=workspace_id,
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=payload or {},
        idempotency_key=idempotency_key,
        status="pending",
    )
    db.add(event)
    db.flush()
    return event
