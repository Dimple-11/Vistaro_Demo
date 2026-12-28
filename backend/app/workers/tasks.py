"""Celery background tasks with workspace RLS isolation, durable jobs, unified publishing dispatcher, and Autopilot tick."""
from __future__ import annotations

from datetime import datetime, timezone
import logging

from sqlalchemy.orm import Session

from app.core.database import AdminSessionLocal, workspace_session
from app.gateway.tools import execute_through_gateway, record_audit
from app.integrations.social_publishers import SocialPublishError, dispatch_social_publish
from app.models.core_engine import ContentItem
from app.models.foundation import Workspace
from app.models.muse_core import MuseAutopilotConfig
from app.models.muse_foundation import DomainEvent, MuseJob, SocialConnection
from app.services.events import emit_event
from app.services.jobs import (
    claim_job,
    distributed_lock,
    enqueue_job,
    mark_job_completed,
    mark_job_failed,
)
from app.services.muse_autopilot import local_date_for_workspace, run_autopilot_config
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _handle_publish_job(db: Session, job: MuseJob) -> dict:
    item_id = job.payload.get("content_item_id")
    if not item_id:
        raise ValueError("Missing content_item_id in publish_content job payload.")

    item = (
        db.query(ContentItem)
        .filter(ContentItem.workspace_id == job.workspace_id, ContentItem.id == item_id)
        .first()
    )
    if not item:
        raise ValueError(f"ContentItem '{item_id}' not found in workspace.")
    if item.status == "published":
        return {"status": "already_published", "content_item_id": item.id, "external_post_id": item.external_post_id}
    if item.status == "cancelled":
        return {"status": "cancelled", "content_item_id": item.id}

    conn = None
    if item.social_connection_id:
        conn = (
            db.query(SocialConnection)
            .filter(SocialConnection.workspace_id == job.workspace_id, SocialConnection.id == item.social_connection_id)
            .first()
        )
    elif item.platform.lower() in ("linkedin", "x", "twitter"):
        conn = (
            db.query(SocialConnection)
            .filter(
                SocialConnection.workspace_id == job.workspace_id,
                SocialConnection.platform == ("x" if item.platform.lower() == "twitter" else item.platform.lower()),
                SocialConnection.status == "connected",
            )
            .first()
        )

    payload = {"title": item.title, "body": item.body, "platform": item.platform}
    gw = execute_through_gateway(
        db,
        workspace_id=job.workspace_id,
        agent_name="Muse Unified Publisher",
        tool_name="publish_content",
        action_type="publish",
        channel=item.platform,
        payload=payload,
        approval_id=item.approval_id,
        idempotency_key=f"publish-{item.id}-v{item.version}",
        executor=lambda: dispatch_social_publish(
            platform=item.platform,
            title=item.title,
            body=item.body,
            connection=conn,
        ),
    )

    if gw.status == "duplicate":
        item.status = "published"
        return {"status": "duplicate", "content_item_id": item.id}
    if gw.status != "executed":
        item.status = "failed"
        item.failure_reason = gw.reason or "Sentinel approval check blocked publishing."
        emit_event(
            db,
            workspace_id=job.workspace_id,
            event_type="content.failed",
            aggregate_type="content_item",
            aggregate_id=item.id,
            payload={"reason": item.failure_reason},
        )
        raise SocialPublishError(item.failure_reason)

    out = gw.output or {}
    item.status = "published"
    item.failure_reason = None
    item.external_post_id = out.get("external_post_id")
    item.published_at = datetime.now(timezone.utc)
    item.is_simulated = bool(out.get("is_simulated", item.is_simulated))
    item.history = [
        *(item.history or []),
        {"version": item.version, "event": "published", "at": item.published_at.isoformat(), "external_post_id": item.external_post_id},
    ]
    emit_event(
        db,
        workspace_id=job.workspace_id,
        event_type="content.published",
        aggregate_type="content_item",
        aggregate_id=item.id,
        payload={"platform": item.platform, "external_post_id": item.external_post_id, "is_simulated": item.is_simulated},
        idempotency_key=f"content.published:{item.id}:v{item.version}",
    )
    return out


def _execute_registered_job(db: Session, job: MuseJob) -> dict:
    if job.job_type == "heartbeat":
        return {"ok": True, "note": job.payload.get("note", "ok")}
    if job.job_type == "publish_content":
        return _handle_publish_job(db, job)
    if job.job_type == "autopilot_run":
        ws = db.query(Workspace).filter(Workspace.id == job.workspace_id).first()
        cfg = (
            db.query(MuseAutopilotConfig)
            .filter(
                MuseAutopilotConfig.workspace_id == job.workspace_id,
                MuseAutopilotConfig.id == job.payload.get("config_id"),
            )
            .first()
        )
        if not ws or not cfg:
            raise ValueError("Autopilot workspace or config not found.")
        return run_autopilot_config(db, workspace=ws, config=cfg, run_date=job.payload.get("run_date"))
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
            result = _execute_registered_job(db, job)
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
            return {"status": "completed", "job_id": job.id, "result": result}
        except Exception as exc:
            logger.warning("Muse job %s failed on attempt %s: %s", job.id, job.attempts, exc)
            mark_job_failed(db, job, error_message=str(exc))
            if job.job_type == "publish_content" and job.status == "dead_letter":
                item_id = job.payload.get("content_item_id")
                if item_id:
                    item = db.query(ContentItem).filter(ContentItem.workspace_id == workspace_id, ContentItem.id == item_id).first()
                    if item and item.status != "published":
                        item.status = "failed"
                        item.failure_reason = str(exc)[:500]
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
    """Unified Celery Beat tick: enqueues due scheduled posts, daily Autopilot configs, and retries due jobs."""
    now = datetime.now(timezone.utc)
    dispatched = 0
    enqueued_autopilot = 0
    enqueued_scheduled = 0

    with AdminSessionLocal() as db:
        with distributed_lock(db, lock_name="muse:scheduler_tick", ttl_seconds=90) as acquired:
            if not acquired:
                return {"status": "locked", "dispatched": 0}

            # 1. Sweep all due scheduled ContentItems into the unified publishing queue (idempotent)
            due_posts = (
                db.query(ContentItem.id, ContentItem.workspace_id, ContentItem.version)
                .filter(
                    ContentItem.status == "scheduled",
                    ContentItem.scheduled_for.is_not(None),
                    ContentItem.scheduled_for <= now,
                )
                .limit(50)
                .all()
            )
            for item_id, ws_id, version in due_posts:
                _job, created = enqueue_job(
                    db,
                    workspace_id=str(ws_id),
                    job_type="publish_content",
                    queue_name="publishing",
                    payload={"content_item_id": str(item_id)},
                    idempotency_key=f"sched-pub-{item_id}-v{version}",
                )
                if created:
                    enqueued_scheduled += 1

            # 2. Sweep enabled Autopilot configs once per local workspace date (idempotent)
            configs = (
                db.query(MuseAutopilotConfig, Workspace)
                .join(Workspace, Workspace.id == MuseAutopilotConfig.workspace_id)
                .filter(MuseAutopilotConfig.is_enabled.is_(True))
                .limit(50)
                .all()
            )
            for cfg, ws in configs:
                today_local = local_date_for_workspace(ws, now)
                if cfg.last_run_date == today_local:
                    continue
                _job, created = enqueue_job(
                    db,
                    workspace_id=str(ws.id),
                    job_type="autopilot_run",
                    queue_name="default",
                    payload={"config_id": str(cfg.id), "run_date": today_local},
                    idempotency_key=f"autopilot-job:{cfg.id}:{today_local}",
                )
                if created:
                    enqueued_autopilot += 1

            # 3. Dispatch due queued/retryable jobs to Celery worker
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
    return {
        "status": "ok",
        "dispatched": dispatched,
        "enqueued_scheduled": enqueued_scheduled,
        "enqueued_autopilot": enqueued_autopilot,
    }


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
