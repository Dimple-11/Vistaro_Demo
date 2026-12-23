"""Celery background tasks with workspace RLS isolation and retry safety."""
from __future__ import annotations

from app.core.database import workspace_session
from app.gateway.tools import record_audit
from app.workers.celery_app import celery_app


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
