"""Celery background tasks with workspace RLS isolation, durable jobs, locks, and retries."""
from __future__ import annotations

from datetime import datetime, timezone
import logging

from app.core.database import AdminSessionLocal, workspace_session
from app.gateway.tools import record_audit
from app.models.muse_foundation import DomainEvent, MuseJob
from app.services.jobs import (
    claim_job,
    distributed_lock,
    mark_job_completed,
    mark_job_failed,
)
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _execute_registered_job(job: MuseJob) -> dict:
    """Dispatch handler registry for durable MuseJob rows.

    Phase 2+ will register publishing, autopilot, campaign generation,
    image/video, and transcription handlers here.
    """
    if job.job_type == "heartbeat":
        return {"ok": True, "note": job.payload.get("note", "ok")}
    raise ValueError(f"Unsupported job_type '{job.job_type}'")


@celery_app.task(bind=True, max_retries=3)
def record_background_heartbeat(self, workspace_id: str, note: str = "ok") -> dict:
    try:
        with workspace_session(workspace_id) as db:
            record_audit(
                db,
                workspace_id=workspace_id,
                actor_type="system",
                actor_id="celery_worker",
                event_type="worker.heartbeat",
                resource_type="workspace",
                resource_id=workspace_id,
                details={"note": note},
            )
        return {"status": "ok", "workspace_id": workspace_id}
    except Exception as exc:
        raise self.retry(exc=exc)


@celery_app.task(bind=True)
def process_muse_job(self, workspace_id: str, job_id: str) -> dict:
    """Execute a single durable MuseJob strictly inside its workspace RLS session."""
    with workspace_session(workspace_id) as db:
        job = claim_job(db, workspace_id=workspace_id, job_id=job_id)
        if not job:
            return {"status": "skipped", "job_id": job_id}
        try:
            result = _execute_registered_job(job)
            mark_job_completed(db, job, result=result)
            record_audit(
                db,
                workspace_id=workspace_id,
                actor_type="system",
                actor_id="muse_job_runner",
                event_type="job.completed",
                resource_type="muse_job",
                resource_id=job.id,
                details={"job_type": job.job_type, "attempts": job.attempts, "request_id": job.request_id},
            )
            return {"status": "completed", "job_id": job.id}
        except Exception as exc:
            logger.warning("Muse job %s failed on attempt %s: %s", job.id, job.attempts, exc)
            mark_job_failed(db, job, error_message=str(exc))
            record_audit(
                db,
                workspace_id=workspace_id,
                actor_type="system",
                actor_id="muse_job_runner",
                event_type=f"job.{job.status}",
                resource_type="muse_job",
                resource_id=job.id,
                details={
                    "job_type": job.job_type,
                    "attempts": job.attempts,
                    "error": str(exc)[:300],
                    "request_id": job.request_id,
                },
            )
            return {"status": job.status, "job_id": job.id}


@celery_app.task
def scheduler_tick() -> dict:
    """Durable Celery Beat tick protected by a distributed DB lease lock."""
    now = datetime.now(timezone.utc)
    dispatched = 0
    with AdminSessionLocal() as db:
        with distributed_lock(db, lock_name="muse:scheduler_tick", ttl_seconds=90) as acquired:
            if not acquired:
                return {"status": "locked", "dispatched": 0}
            due_jobs = (
                db.query(MuseJob.id, MuseJob.workspace_id)
                .filter(
                    MuseJob.status.in_(("queued", "failed")),
                    (MuseJob.next_retry_at.is_(None)) | (MuseJob.next_retry_at <= now),
                )
                .order_by(MuseJob.created_at.asc())
                .limit(50)
                .all()
            )
            for job_id, ws_id in due_jobs:
                process_muse_job.delay(str(ws_id), str(job_id))
                dispatched += 1
        db.commit()
    return {"status": "ok", "dispatched": dispatched}


@celery_app.task
def dispatch_domain_events_tick() -> dict:
    """Flush pending transactional outbox events safely (idempotent)."""
    now = datetime.now(timezone.utc)
    flushed = 0
    with AdminSessionLocal() as db:
        with distributed_lock(db, lock_name="muse:outbox_dispatch", ttl_seconds=60) as acquired:
            if not acquired:
                return {"status": "locked", "flushed": 0}
            events = (
                db.query(DomainEvent)
                .filter(DomainEvent.status == "pending")
                .order_by(DomainEvent.created_at.asc())
                .limit(100)
                .all()
            )
            for event in events:
                event.attempts += 1
                event.status = "dispatched"
                event.published_at = now
                flushed += 1
        db.commit()
    return {"status": "ok", "flushed": flushed}
