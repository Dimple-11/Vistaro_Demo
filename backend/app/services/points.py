"""Atomic, append-only Muse Points ledger with hold -> commit -> refund semantics.

Guarantees:
- Every mutation locks the workspace row (SELECT ... FOR UPDATE).
- Idempotency keys prevent double-grants, double-holds, double-commits, or double-refunds.
- A failed async job (image, video clip, render) refunds its hold so customers are never charged.
- muse_points_ledger is append-only (enforced by PostgreSQL trigger + revoked UPDATE/DELETE).
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.plans import get_plan_limits
from app.models.foundation import Workspace
from app.models.muse_foundation import MusePointsLedger


class InsufficientPointsError(HTTPException):
    def __init__(self, required: int, available: int) -> None:
        super().__init__(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Insufficient Muse Points: need {required}, have {available} available.",
        )


def _lock_workspace(db: Session, workspace_id: str) -> Workspace:
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id)
        .with_for_update()
        .populate_existing()
        .first()
    )
    if not ws:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return ws


def _find_by_idempotency(db: Session, workspace_id: str, idempotency_key: str | None) -> MusePointsLedger | None:
    if not idempotency_key:
        return None
    return (
        db.query(MusePointsLedger)
        .filter(
            MusePointsLedger.workspace_id == workspace_id,
            MusePointsLedger.idempotency_key == idempotency_key,
        )
        .first()
    )


def initialize_workspace_points(db: Session, workspace: Workspace, *, plan_code: str = "free") -> MusePointsLedger:
    limits = get_plan_limits(plan_code)
    workspace.points_balance = limits.included_points
    workspace.points_held = 0
    entry = MusePointsLedger(
        workspace_id=workspace.id,
        entry_type="grant",
        points_delta=limits.included_points,
        held_delta=0,
        balance_after=workspace.points_balance,
        held_after=0,
        reference_type="signup",
        reference_id=workspace.id,
        idempotency_key=f"init-points-{workspace.id}",
        description=f"Initial {limits.name} Muse Points balance",
    )
    db.add(entry)
    db.flush()
    return entry


def grant_points(
    db: Session,
    *,
    workspace_id: str,
    amount: int,
    description: str,
    reference_type: str = "manual",
    reference_id: str | None = None,
    idempotency_key: str | None = None,
) -> MusePointsLedger:
    if amount <= 0:
        raise ValueError("Grant amount must be positive")
    existing = _find_by_idempotency(db, workspace_id, idempotency_key)
    if existing:
        return existing

    ws = _lock_workspace(db, workspace_id)
    ws.points_balance += amount
    entry = MusePointsLedger(
        workspace_id=ws.id,
        entry_type="grant",
        points_delta=amount,
        held_delta=0,
        balance_after=ws.points_balance,
        held_after=ws.points_held,
        reference_type=reference_type,
        reference_id=reference_id,
        idempotency_key=idempotency_key,
        description=description,
    )
    db.add(entry)
    db.flush()
    return entry


def hold_points(
    db: Session,
    *,
    workspace_id: str,
    amount: int,
    description: str,
    reference_type: str,
    reference_id: str,
    idempotency_key: str | None = None,
) -> MusePointsLedger:
    """Reserve Points prior to launching an async paid job."""
    if amount <= 0:
        raise ValueError("Hold amount must be positive")
    existing = _find_by_idempotency(db, workspace_id, idempotency_key)
    if existing:
        return existing

    ws = _lock_workspace(db, workspace_id)
    available = ws.points_balance - ws.points_held
    if available < amount:
        raise InsufficientPointsError(required=amount, available=available)

    ws.points_held += amount
    hold_id = str(uuid4())
    entry = MusePointsLedger(
        workspace_id=ws.id,
        entry_type="hold",
        points_delta=0,
        held_delta=amount,
        balance_after=ws.points_balance,
        held_after=ws.points_held,
        hold_id=hold_id,
        reference_type=reference_type,
        reference_id=reference_id,
        idempotency_key=idempotency_key,
        description=description,
    )
    db.add(entry)
    db.flush()
    return entry


def _get_hold_state(db: Session, workspace_id: str, hold_id: str) -> tuple[MusePointsLedger, MusePointsLedger | None]:
    hold = (
        db.query(MusePointsLedger)
        .filter(
            MusePointsLedger.workspace_id == workspace_id,
            MusePointsLedger.hold_id == hold_id,
            MusePointsLedger.entry_type == "hold",
        )
        .first()
    )
    if not hold:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Points hold not found")
    settlement = (
        db.query(MusePointsLedger)
        .filter(
            MusePointsLedger.workspace_id == workspace_id,
            MusePointsLedger.hold_id == hold_id,
            MusePointsLedger.entry_type.in_(("commit", "refund")),
        )
        .first()
    )
    return hold, settlement


def commit_hold(
    db: Session,
    *,
    workspace_id: str,
    hold_id: str,
    description: str | None = None,
    idempotency_key: str | None = None,
) -> MusePointsLedger:
    """Finalize a hold after the async job succeeds (deducts from balance & releases hold)."""
    existing = _find_by_idempotency(db, workspace_id, idempotency_key)
    if existing:
        return existing

    ws = _lock_workspace(db, workspace_id)
    hold, settlement = _get_hold_state(db, workspace_id, hold_id)
    if settlement:
        if settlement.entry_type == "commit":
            return settlement
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Points hold was already refunded")

    amount = hold.held_delta
    ws.points_held = max(0, ws.points_held - amount)
    ws.points_balance = max(0, ws.points_balance - amount)
    entry = MusePointsLedger(
        workspace_id=ws.id,
        entry_type="commit",
        points_delta=-amount,
        held_delta=-amount,
        balance_after=ws.points_balance,
        held_after=ws.points_held,
        hold_id=hold.hold_id,
        reference_type=hold.reference_type,
        reference_id=hold.reference_id,
        idempotency_key=idempotency_key or f"commit-{hold_id}",
        description=description or f"Committed: {hold.description}",
    )
    db.add(entry)
    db.flush()
    return entry


def refund_hold(
    db: Session,
    *,
    workspace_id: str,
    hold_id: str,
    reason: str = "Job failed",
    idempotency_key: str | None = None,
) -> MusePointsLedger:
    """Release a hold without charging the customer (used on failed/cancelled jobs)."""
    existing = _find_by_idempotency(db, workspace_id, idempotency_key)
    if existing:
        return existing

    ws = _lock_workspace(db, workspace_id)
    hold, settlement = _get_hold_state(db, workspace_id, hold_id)
    if settlement:
        if settlement.entry_type == "refund":
            return settlement
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Points hold was already committed")

    amount = hold.held_delta
    ws.points_held = max(0, ws.points_held - amount)
    entry = MusePointsLedger(
        workspace_id=ws.id,
        entry_type="refund",
        points_delta=0,
        held_delta=-amount,
        balance_after=ws.points_balance,
        held_after=ws.points_held,
        hold_id=hold.hold_id,
        reference_type=hold.reference_type,
        reference_id=hold.reference_id,
        idempotency_key=idempotency_key or f"refund-{hold_id}",
        description=f"Refunded ({reason}): {hold.description}",
    )
    db.add(entry)
    db.flush()
    return entry


def get_points_summary(db: Session, workspace: Workspace, *, limit: int = 25) -> dict[str, Any]:
    entries = (
        db.query(MusePointsLedger)
        .filter(MusePointsLedger.workspace_id == workspace.id)
        .order_by(desc(MusePointsLedger.created_at))
        .limit(limit)
        .all()
    )
    return {
        "balance": workspace.points_balance,
        "held": workspace.points_held,
        "available": max(0, workspace.points_balance - workspace.points_held),
        "ledger": [
            {
                "id": e.id,
                "entry_type": e.entry_type,
                "points_delta": e.points_delta,
                "held_delta": e.held_delta,
                "balance_after": e.balance_after,
                "held_after": e.held_after,
                "hold_id": e.hold_id,
                "reference_type": e.reference_type,
                "reference_id": e.reference_id,
                "description": e.description,
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
    }
