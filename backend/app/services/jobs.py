"""Durable job runner with idempotency, exponential backoff, DLQ, and distributed scheduler locks."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Generator
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.muse_foundation import MuseJob, SchedulerLock


def compute_backoff_seconds(attempts: int, *, base_seconds: int = 15, cap_seconds: int = 900) -> int:
    """Exponential backoff capped at 15 minutes."""
    return min(cap_seconds, base_seconds * (2 ** max(0, attempts - 1)))


def enqueue_job(
    db: Session,
    *,
    workspace_id: str,
    job_type: str,
    payload: dict[str, Any] | None = None,
    queue_name: str = "default",
    idempotency_key: str | None = None,
    max_attempts: int | None = None,
    run_at: datetime | None = None,
    request_id: str | None = None,
) -> tuple[MuseJob, bool]:
    """Create a durable MuseJob row. Returns (job, created_new)."""
    if idempotency_key:
        existing = (
            db.query(MuseJob)
            .filter(MuseJob.workspace_id == workspace_id, MuseJob.idempotency_key == idempotency_key)
            .first()
        )
        if existing:
            return existing, False

    job = MuseJob(
        workspace_id=workspace_id,
        job_type=job_type,
        queue_name=queue_name,
        status="queued",
        idempotency_key=idempotency_key,
        payload=payload or {},
        max_attempts=max_attempts or settings.MUSE_JOB_MAX_ATTEMPTS,
        next_retry_at=run_at,
        request_id=request_id or str(uuid4())[:12],
    )
    db.add(job)
    db.flush()
    return job, True


def claim_job(db: Session, *, workspace_id: str, job_id: str) -> MuseJob | None:
    """Atomically transition a queued/failed job to running via row lock."""
    now = datetime.now(timezone.utc)
    job = (
        db.query(MuseJob)
        .filter(
            MuseJob.id == job_id,
            MuseJob.workspace_id == workspace_id,
            MuseJob.status.in_(("queued", "failed")),
        )
        .with_for_update(skip_locked=True)
        .first()
    )
    if not job:
        return None
    if job.next_retry_at and job.next_retry_at > now:
        return None
    job.status = "running"
    job.attempts += 1
    job.started_at = now
    db.flush()
    return job


def mark_job_completed(db: Session, job: MuseJob, *, result: dict[str, Any] | None = None) -> MuseJob:
    job.status = "completed"
    job.result = result or {}
    job.error_message = None
    job.next_retry_at = None
    job.completed_at = datetime.now(timezone.utc)
    db.flush()
    return job


def mark_job_failed(db: Session, job: MuseJob, *, error_message: str) -> MuseJob:
    """Mark failure; schedule exponential backoff retry or move to dead_letter when exhausted."""
    now = datetime.now(timezone.utc)
    job.error_message = error_message[:2000]
    if job.attempts >= job.max_attempts:
        job.status = "dead_letter"
        job.dead_lettered_at = now
        job.next_retry_at = None
    else:
        job.status = "failed"
        delay = compute_backoff_seconds(job.attempts)
        job.next_retry_at = now + timedelta(seconds=delay)
    db.flush()
    return job


def retry_dead_letter_job(db: Session, *, workspace_id: str, job_id: str) -> MuseJob | None:
    job = (
        db.query(MuseJob)
        .filter(
            MuseJob.id == job_id,
            MuseJob.workspace_id == workspace_id,
            MuseJob.status.in_(("dead_letter", "failed")),
        )
        .with_for_update()
        .first()
    )
    if not job:
        return None
    job.status = "queued"
    job.attempts = 0
    job.dead_lettered_at = None
    job.next_retry_at = None
    job.error_message = None
    db.flush()
    return job


def acquire_lock(
    db: Session,
    *,
    lock_name: str,
    owner_id: str,
    ttl_seconds: int = 120,
    workspace_id: str | None = None,
) -> bool:
    """Acquire a distributed DB lease lock; reclaims expired leases safely."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=ttl_seconds)

    existing = (
        db.query(SchedulerLock)
        .filter(SchedulerLock.lock_name == lock_name)
        .with_for_update(skip_locked=True)
        .first()
    )
    if existing:
        if existing.expires_at > now and existing.owner_id != owner_id:
            return False
        existing.owner_id = owner_id
        existing.acquired_at = now
        existing.expires_at = expires_at
        existing.workspace_id = workspace_id
        db.flush()
        return True

    try:
        savepoint = db.begin_nested()
        db.add(
            SchedulerLock(
                lock_name=lock_name,
                owner_id=owner_id,
                workspace_id=workspace_id,
                acquired_at=now,
                expires_at=expires_at,
            )
        )
        savepoint.commit()
        return True
    except IntegrityError:
        savepoint.rollback()
        return False


def release_lock(db: Session, *, lock_name: str, owner_id: str) -> None:
    lock = (
        db.query(SchedulerLock)
        .filter(SchedulerLock.lock_name == lock_name, SchedulerLock.owner_id == owner_id)
        .first()
    )
    if lock:
        db.delete(lock)
        db.flush()


@contextmanager
def distributed_lock(
    db: Session,
    *,
    lock_name: str,
    ttl_seconds: int = 120,
    workspace_id: str | None = None,
) -> Generator[bool, None, None]:
    """Context manager yielding True iff this caller holds the lease."""
    owner_id = f"worker-{uuid4().hex[:12]}"
    acquired = acquire_lock(db, lock_name=lock_name, owner_id=owner_id, ttl_seconds=ttl_seconds, workspace_id=workspace_id)
    try:
        yield acquired
    finally:
        if acquired:
            release_lock(db, lock_name=lock_name, owner_id=owner_id)
