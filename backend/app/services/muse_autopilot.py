"""Autopilot runner: durable, idempotent daily drafts routed strictly to 'in_review' (never auto-publish)."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.agents.muse_agent import generate_content_draft
from app.core.plans import get_plan_limits
from app.gateway.tools import compute_content_hash, execute_through_gateway, record_audit
from app.models.core_engine import ContentItem
from app.models.foundation import Workspace
from app.models.muse_core import MuseAutopilotConfig, MuseAutopilotRun
from app.services.brand_context import brand_context_provider
from app.services.events import emit_event


def local_date_for_workspace(workspace: Workspace, now_utc: datetime | None = None) -> str:
    now = now_utc or datetime.now(timezone.utc)
    try:
        tz = ZoneInfo(workspace.timezone or "Asia/Kolkata")
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")
    return now.astimezone(tz).strftime("%Y-%m-%d")


def run_autopilot_config(
    db: Session,
    *,
    workspace: Workspace,
    config: MuseAutopilotConfig,
    run_date: str | None = None,
    force_manual_key: str | None = None,
) -> dict:
    """Execute one Autopilot run for `run_date`. Creates drafts in `in_review` only."""
    date_str = run_date or local_date_for_workspace(workspace)
    idem_key = force_manual_key or f"autopilot:{config.id}:{date_str}"

    existing = (
        db.query(MuseAutopilotRun)
        .filter(MuseAutopilotRun.workspace_id == workspace.id, MuseAutopilotRun.idempotency_key == idem_key)
        .first()
    )
    if existing:
        return {"status": "duplicate", "run_id": existing.id, "drafts_created": existing.drafts_created, "run_date": date_str}

    plan = get_plan_limits(workspace.credit_plan)
    already_today = (
        db.query(MuseAutopilotRun)
        .filter(
            MuseAutopilotRun.workspace_id == workspace.id,
            MuseAutopilotRun.run_date == date_str,
            MuseAutopilotRun.status == "completed",
        )
        .all()
    )
    used_today = sum(r.drafts_created for r in already_today)
    remaining = max(0, plan.daily_autopilot_posts - used_today)
    target_count = min(config.daily_post_count, remaining)

    run = MuseAutopilotRun(
        workspace_id=workspace.id,
        config_id=config.id,
        run_date=date_str,
        idempotency_key=idem_key,
        status="running",
        drafts_created=0,
    )
    db.add(run)
    db.flush()

    if target_count <= 0:
        run.status = "completed"
        run.error_message = f"Daily plan cap reached ({used_today}/{plan.daily_autopilot_posts} Autopilot drafts for {date_str})."
        config.last_run_date = date_str
        config.last_run_at = datetime.now(timezone.utc)
        config.last_error = run.error_message
        db.flush()
        return {"status": "capped", "run_id": run.id, "drafts_created": 0, "reason": run.error_message}

    ctx = brand_context_provider.resolve(
        db,
        workspace_id=workspace.id,
        language=config.language,
        sub_brand_id=config.sub_brand_id,
        voice_profile_id=config.voice_profile_id,
    )

    created_ids: list[str] = []
    try:
        for idx in range(1, target_count + 1):
            brief = f"{config.theme} (Autopilot {date_str} #{idx})"
            draft = generate_content_draft(
                db,
                workspace_id=workspace.id,
                brief=brief,
                content_type=config.channel if config.channel in ("reel_script", "carousel", "newsletter") else "post",
                language=config.language,
                platform=config.channel,
                voice=ctx.tone,
                persona=ctx.persona,
                target_audience=ctx.target_audience,
                guidelines=ctx.guidelines,
                words_to_use=ctx.preferred_phrases,
                words_to_avoid=ctx.forbidden_phrases,
                sample_posts=ctx.sample_posts,
                feature="autopilot",
            )
            title = f"{config.name} — {date_str} #{idx}"
            payload_hash = compute_content_hash({"title": title, "body": draft["body"], "platform": config.channel})
            item = ContentItem(
                workspace_id=workspace.id,
                sub_brand_id=ctx.sub_brand_id,
                voice_profile_id=ctx.voice_profile_id,
                voice_profile_version=ctx.voice_version,
                autopilot_config_id=config.id,
                title=title,
                content_type=config.channel if config.channel in ("reel_script", "carousel", "newsletter") else "post",
                language=config.language,
                platform=config.channel,
                body=draft["body"],
                variants=draft["variants"],
                brand_check_score=draft["brand_check_score"],
                forbidden_violations=draft["forbidden_violations"],
                brief_source="autopilot",
                category="autopilot",
                status="in_review",
                content_hash=payload_hash,
                history=[{"version": 1, "body": draft["body"], "at": datetime.now(timezone.utc).isoformat(), "event": "autopilot_draft"}],
                is_simulated=draft["is_simulated"],
            )
            db.add(item)
            db.flush()

            # Non-negotiable rule: Autopilot ONLY queues for human approval; NEVER auto-publishes.
            gw = execute_through_gateway(
                db,
                workspace_id=workspace.id,
                agent_name="Muse Autopilot",
                tool_name="publish_content",
                action_type="publish",
                channel=item.platform,
                payload={"title": item.title, "body": item.body, "platform": item.platform},
                idempotency_key=f"autopilot-approval-{item.id}",
            )
            item.approval_id = gw.approval_id
            created_ids.append(item.id)
            emit_event(
                db,
                workspace_id=workspace.id,
                event_type="content.drafted",
                aggregate_type="content_item",
                aggregate_id=item.id,
                payload={"source": "autopilot", "config_id": config.id, "run_date": date_str},
                idempotency_key=f"content.drafted:{item.id}",
            )

        run.status = "completed"
        run.drafts_created = len(created_ids)
        config.last_run_date = date_str
        config.last_run_at = datetime.now(timezone.utc)
        config.last_error = None
        record_audit(
            db,
            workspace_id=workspace.id,
            actor_type="agent",
            actor_id="Muse Autopilot",
            event_type="autopilot.run_completed",
            resource_type="muse_autopilot_config",
            resource_id=config.id,
            details={"run_date": date_str, "drafts_created": len(created_ids), "status": "in_review"},
        )
        db.flush()
        return {"status": "completed", "run_id": run.id, "drafts_created": len(created_ids), "content_item_ids": created_ids, "run_date": date_str}
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)[:500]
        config.last_error = run.error_message
        db.flush()
        raise
