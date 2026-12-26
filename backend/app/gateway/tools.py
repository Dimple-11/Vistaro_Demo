"""Tool Gateway & Sentinel Policy Enforcement Engine.

Non-negotiable rules #1, #2, #6:
agent -> tool gateway -> role-based policy check -> approval queue (if required)
-> idempotent execution -> append-only audit log.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.models.foundation import Approval, AuditEvent, Policy, Workspace

# Actions that ALWAYS require human approval regardless of custom policy.
ALWAYS_REQUIRE_APPROVAL_TOOLS = {
    "publish_content",
    "publish_wordpress",
    "upload_youtube",
    "post_social_reply",
    "send_email",
    "send_whatsapp",
    "send_support_reply",
    "send_payment_reminder",
    "launch_experiment",
    "spend_points",
}


def compute_content_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class ToolGatewayResult:
    status: str  # executed | queued_for_approval | blocked | duplicate
    approval_id: str | None = None
    reason: str | None = None
    output: dict[str, Any] | None = None


def evaluate_policy(
    db: Session,
    workspace_id: str,
    agent_name: str,
    tool_name: str,
) -> tuple[str, str]:
    """Return (decision, risk_level) where decision is allow | approve | block."""
    if tool_name in ALWAYS_REQUIRE_APPROVAL_TOOLS:
        # Check if explicitly blocked by a custom policy first
        policies = (
            db.query(Policy)
            .filter(Policy.workspace_id == workspace_id, Policy.is_active.is_(True))
            .all()
        )
        for p in policies:
            if (p.agent_name in ("*", agent_name)) and (p.tool_name in ("*", tool_name)):
                if p.action == "block":
                    return "block", p.risk_level
        return "approve", "high"

    policies = (
        db.query(Policy)
        .filter(Policy.workspace_id == workspace_id, Policy.is_active.is_(True))
        .all()
    )
    for p in policies:
        if (p.agent_name in ("*", agent_name)) and (p.tool_name in ("*", tool_name)):
            return p.action, p.risk_level

    return "allow", "low"


def record_audit(
    db: Session,
    *,
    workspace_id: str,
    actor_type: str,
    actor_id: str,
    event_type: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        workspace_id=workspace_id,
        actor_type=actor_type,
        actor_id=actor_id,
        event_type=event_type,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
    )
    db.add(event)
    db.flush()
    return event


def execute_through_gateway(
    db: Session,
    *,
    workspace_id: str,
    agent_name: str,
    tool_name: str,
    action_type: str,
    payload: dict[str, Any],
    channel: str = "internal",
    recipient: str | None = None,
    idempotency_key: str | None = None,
    approval_id: str | None = None,
    executor: Callable[[], dict[str, Any]] | None = None,
) -> ToolGatewayResult:
    """Route every agent action through policy, Sentinel approval, idempotency, and audit."""
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if ws and ws.kill_switch_active:
        record_audit(
            db,
            workspace_id=workspace_id,
            actor_type="agent",
            actor_id=agent_name,
            event_type="tool.blocked.kill_switch",
            resource_type="tool",
            resource_id=tool_name,
            details={"reason": "Workspace kill switch is active"},
        )
        return ToolGatewayResult(status="blocked", reason="Workspace kill switch is active")

    # Idempotency check: never execute the same action twice
    if idempotency_key:
        existing_exec = (
            db.query(Approval)
            .filter(
                Approval.workspace_id == workspace_id,
                Approval.idempotency_key == idempotency_key,
                Approval.status == "executed",
            )
            .first()
        )
        if existing_exec:
            return ToolGatewayResult(
                status="duplicate",
                approval_id=existing_exec.id,
                reason="Action already executed with this idempotency key",
            )

    content_hash = compute_content_hash(payload)

    # Check if caller supplied an existing approval
    if approval_id:
        approval = (
            db.query(Approval)
            .filter(Approval.id == approval_id, Approval.workspace_id == workspace_id)
            .first()
        )
        if not approval:
            return ToolGatewayResult(status="blocked", reason="Approval record not found")
        if approval.content_hash != content_hash:
            approval.status = "invalidated"
            record_audit(
                db,
                workspace_id=workspace_id,
                actor_type="system",
                actor_id="sentinel",
                event_type="approval.invalidated_on_edit",
                resource_type="approval",
                resource_id=approval.id,
                details={"tool_name": tool_name},
            )
            return ToolGatewayResult(
                status="blocked",
                approval_id=approval.id,
                reason="Content changed after approval; new approval required",
            )
        if approval.status != "approved":
            return ToolGatewayResult(
                status="blocked",
                approval_id=approval.id,
                reason=f"Approval status is '{approval.status}', not 'approved'",
            )
        output = executor() if executor else {"executed": True}
        approval.status = "executed"
        approval.idempotency_key = idempotency_key or approval.idempotency_key
        record_audit(
            db,
            workspace_id=workspace_id,
            actor_type="agent",
            actor_id=agent_name,
            event_type="tool.executed",
            resource_type="approval",
            resource_id=approval.id,
            details={"tool_name": tool_name, "channel": channel, "recipient": recipient},
        )
        return ToolGatewayResult(status="executed", approval_id=approval.id, output=output)

    # Otherwise evaluate policy
    decision, risk_level = evaluate_policy(db, workspace_id, agent_name, tool_name)
    if decision == "block":
        record_audit(
            db,
            workspace_id=workspace_id,
            actor_type="agent",
            actor_id=agent_name,
            event_type="tool.blocked.policy",
            resource_type="tool",
            resource_id=tool_name,
            details={"risk_level": risk_level},
        )
        return ToolGatewayResult(status="blocked", reason=f"Blocked by Sentinel policy for {tool_name}")

    if decision == "approve":
        approval = Approval(
            workspace_id=workspace_id,
            agent_name=agent_name,
            tool_name=tool_name,
            action_type=action_type,
            channel=channel,
            recipient=recipient,
            risk_level=risk_level,
            status="pending",
            payload=payload,
            content_hash=content_hash,
            idempotency_key=idempotency_key,
            scheduled_for=datetime.now(timezone.utc),
        )
        db.add(approval)
        db.flush()
        record_audit(
            db,
            workspace_id=workspace_id,
            actor_type="agent",
            actor_id=agent_name,
            event_type="approval.requested",
            resource_type="approval",
            resource_id=approval.id,
            details={"tool_name": tool_name, "channel": channel, "risk_level": risk_level},
        )
        return ToolGatewayResult(status="queued_for_approval", approval_id=approval.id)

    # Allowed directly (low-risk internal actions only)
    output = executor() if executor else {"executed": True}
    record_audit(
        db,
        workspace_id=workspace_id,
        actor_type="agent",
        actor_id=agent_name,
        event_type="tool.executed.direct",
        resource_type="tool",
        resource_id=tool_name,
        details={"action_type": action_type},
    )
    return ToolGatewayResult(status="executed", output=output)


class SentinelGatewayAdapter:
    """Thin replaceable adapter boundary for Vistaro Sentinel."""

    def execute(
        self,
        db: Session,
        *,
        workspace_id: str,
        agent_name: str,
        tool_name: str,
        action_type: str,
        payload: dict[str, Any],
        channel: str = "internal",
        recipient: str | None = None,
        idempotency_key: str | None = None,
        approval_id: str | None = None,
        executor: Callable[[], dict[str, Any]] | None = None,
    ) -> ToolGatewayResult:
        return execute_through_gateway(
            db,
            workspace_id=workspace_id,
            agent_name=agent_name,
            tool_name=tool_name,
            action_type=action_type,
            payload=payload,
            channel=channel,
            recipient=recipient,
            idempotency_key=idempotency_key,
            approval_id=approval_id,
            executor=executor,
        )


sentinel_gateway = SentinelGatewayAdapter()
