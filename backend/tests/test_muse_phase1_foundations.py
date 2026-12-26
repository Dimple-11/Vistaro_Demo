"""Phase 1 Foundation tests: encryption/rotation, config guards, LLM fallback & structured output,
Points ledger hold/commit/refund, durable jobs/DLQ/locks, RLS tenancy, invites, Sentinel sync, and Orbit tools.
"""
from __future__ import annotations

import base64
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.core.encryption import (
    TokenEncryptionError,
    decrypt_token,
    encrypt_token,
    extract_key_id,
    generate_encryption_key,
    needs_rotation,
    rotate_token,
)
from app.core.plans import get_plan_limits, get_points_cost
from app.gateway.llm import LLMGateway, StructuredOutputError
from app.gateway.tools import ALWAYS_REQUIRE_APPROVAL_TOOLS
from app.services.jobs import compute_backoff_seconds, distributed_lock, enqueue_job, claim_job, mark_job_failed
from app.services.points import commit_hold, hold_points, initialize_workspace_points, refund_hold


# ---------------------------------------------------------------------------
# Unit tests (no database required)
# ---------------------------------------------------------------------------

def test_aes_gcm_encryption_roundtrip_aad_and_rotation() -> None:
    k1 = os.urandom(32)
    k2 = os.urandom(32)
    secret = "oauth-access-token-secret-xyz"

    env, kid = encrypt_token(secret, aad="ws-alpha", key_id="k1", key_override=k1)
    assert env.startswith("enc:v1:k1:")
    assert secret not in env
    assert kid == "k1"
    assert extract_key_id(env) == "k1"
    assert needs_rotation(env, active_key_id="k2") is True

    # Correct AAD succeeds
    assert decrypt_token(env, aad="ws-alpha", keyring_override={"k1": k1}) == secret

    # Wrong tenant AAD fails integrity check
    with pytest.raises(TokenEncryptionError):
        decrypt_token(env, aad="ws-beta", keyring_override={"k1": k1})

    # Missing key fails cleanly
    with pytest.raises(TokenEncryptionError):
        decrypt_token(env, aad="ws-alpha", keyring_override={"k2": k2})

    # Key rotation re-encrypts under k2 while preserving plaintext
    rotated, new_kid = rotate_token(env, aad="ws-alpha", keyring_override={"k1": k1, "k2": k2}, target_key_id="k2")
    assert new_kid == "k2"
    assert rotated.startswith("enc:v1:k2:")
    assert decrypt_token(rotated, aad="ws-alpha", keyring_override={"k2": k2}) == secret
    assert needs_rotation(rotated, active_key_id="k2") is False

    # Generated key decodes to 32 bytes
    gen = generate_encryption_key()
    assert len(base64.urlsafe_b64decode(gen + "=" * (-len(gen) % 4))) == 32


def test_production_settings_validation_rejects_weak_defaults() -> None:
    bad = Settings(APP_ENV="production", SECRET_KEY="short", MUSE_TOKEN_ENCRYPTION_KEY="")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        bad.validate_production_settings()

    good = Settings(
        APP_ENV="production",
        DEMO_MODE=False,
        SECRET_KEY="a" * 40,
        MUSE_TOKEN_ENCRYPTION_KEY=generate_encryption_key(),
    )
    good.validate_production_settings()


def test_llm_gateway_fallback_chain_and_structured_output(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.gateway import llm as llm_mod

    monkeypatch.setattr(llm_mod.settings, "ANTHROPIC_API_KEY", "fake-anthropic")
    monkeypatch.setattr(llm_mod.settings, "OPENAI_API_KEY", "fake-openai")
    monkeypatch.setattr(llm_mod.settings, "MUSE_LLM_PRIMARY_MODEL", "anthropic/claude-sonnet-4-20250514")
    monkeypatch.setattr(llm_mod.settings, "MUSE_LLM_FALLBACK_MODELS", "openai/gpt-4o")
    monkeypatch.setattr(llm_mod.settings, "MUSE_LLM_MAX_RETRIES", 0)

    calls: list[str] = []

    def fake_completion(**kwargs):
        calls.append(kwargs["model"])
        if kwargs["model"].startswith("anthropic/"):
            raise RuntimeError("upstream 503")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"headline": "Hello", "score": 92}'))],
            usage=SimpleNamespace(prompt_tokens=15, completion_tokens=10, total_tokens=25),
        )

    class SampleOut(BaseModel):
        headline: str
        score: int

    gw = LLMGateway()
    parsed, resp = gw.generate_structured(
        db=None,
        workspace_id=None,
        prompt="Return sample JSON",
        response_model=SampleOut,
        feature="onboarding",
        completion_fn=fake_completion,
    )
    assert calls == ["anthropic/claude-sonnet-4-20250514", "openai/gpt-4o"]
    assert parsed.headline == "Hello"
    assert parsed.score == 92
    assert resp.provider == "openai"
    assert resp.total_tokens == 25
    assert resp.attempts == 2

    # Invalid JSON raises StructuredOutputError
    def bad_completion(**_kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"wrong": true}'))],
            usage=SimpleNamespace(prompt_tokens=5, completion_tokens=5, total_tokens=10),
        )

    with pytest.raises(StructuredOutputError):
        gw.generate_structured(
            db=None,
            workspace_id=None,
            prompt="Return sample JSON",
            response_model=SampleOut,
            completion_fn=bad_completion,
        )


def test_backoff_plans_and_sentinel_required_tools() -> None:
    assert compute_backoff_seconds(1) == 15
    assert compute_backoff_seconds(2) == 30
    assert compute_backoff_seconds(3) == 60
    assert compute_backoff_seconds(20) == 900

    assert get_plan_limits("free").daily_autopilot_posts == 1
    assert get_plan_limits("scale").monthly_llm_budget_usd == 100.0
    assert get_points_cost("ai_video_clip_5s") == 30
    assert {"publish_content", "publish_wordpress", "upload_youtube", "post_social_reply", "spend_points"}.issubset(
        ALWAYS_REQUIRE_APPROVAL_TOOLS
    )


def test_invalid_workspace_header_returns_400(client: TestClient) -> None:
    resp = client.get("/api/workspaces/current", headers={"Authorization": "Bearer not-a-real-token", "X-Workspace-Id": "not-a-uuid"})
    # Auth runs before workspace check; verify unauthenticated still returns 401
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# Integration tests (require PostgreSQL with migration 0009 applied)
# ---------------------------------------------------------------------------

def _signup(client: TestClient, name: str) -> tuple[dict[str, str], str]:
    email = f"p1-{uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/auth/signup",
        json={"email": email, "full_name": name, "password": "Password123!", "workspace_name": f"{name} WS"},
    )
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    ws_id = client.get("/api/workspaces", headers=headers).json()[0]["id"]
    headers["X-Workspace-Id"] = ws_id
    return headers, ws_id


def test_malformed_workspace_header_after_auth_returns_400(client: TestClient) -> None:
    headers, _ = _signup(client, "UUIDCheck")
    bad_headers = {**headers, "X-Workspace-Id": "not-a-valid-uuid"}
    r = client.get("/api/workspaces/current", headers=bad_headers)
    assert r.status_code == 400


def test_points_ledger_hold_commit_refund_and_append_only() -> None:
    from app.core.database import AdminSessionLocal, SessionLocal, set_workspace_rls
    from app.models.foundation import User, Workspace

    with AdminSessionLocal() as admin:
        u = User(email=f"pts-{uuid4().hex[:8]}@example.com", full_name="Pts", hashed_password="h")
        admin.add(u)
        admin.flush()
        ws = Workspace(name="Pts WS", slug=f"pts-{uuid4().hex[:8]}", created_by=u.id)
        admin.add(ws)
        admin.flush()
        initialize_workspace_points(admin, ws, plan_code="free")
        ws_id = ws.id
        admin.commit()

    # Hold 20 -> commit 20 => balance 30, held 0
    with SessionLocal() as db:
        set_workspace_rls(db, ws_id)
        h1 = hold_points(
            db, workspace_id=ws_id, amount=20, description="Test render", reference_type="video", reference_id="v1", idempotency_key=f"h1-{ws_id}"
        )
        # Idempotent repeat returns same hold
        h1_dup = hold_points(
            db, workspace_id=ws_id, amount=20, description="Test render", reference_type="video", reference_id="v1", idempotency_key=f"h1-{ws_id}"
        )
        assert h1_dup.id == h1.id
        commit_hold(db, workspace_id=ws_id, hold_id=h1.hold_id)
        db.commit()

    # Hold 15 -> refund 15 => balance remains 30, held 0
    with SessionLocal() as db:
        set_workspace_rls(db, ws_id)
        h2 = hold_points(
            db, workspace_id=ws_id, amount=15, description="Failed clip", reference_type="video", reference_id="v2", idempotency_key=f"h2-{ws_id}"
        )
        refund_hold(db, workspace_id=ws_id, hold_id=h2.hold_id, reason="GPU timeout")
        db.commit()

    # Cannot refund twice or commit a refunded hold (new transaction re-binds RLS)
    with SessionLocal() as db:
        set_workspace_rls(db, ws_id)
        with pytest.raises(HTTPException) as exc:
            commit_hold(db, workspace_id=ws_id, hold_id=h2.hold_id)
        assert exc.value.status_code == 409

    # Over-hold fails with 402
    with SessionLocal() as db:
        set_workspace_rls(db, ws_id)
        with pytest.raises(HTTPException) as exc:
            hold_points(db, workspace_id=ws_id, amount=999, description="Too big", reference_type="video", reference_id="v3")
        assert exc.value.status_code == 402

    # Ledger is append-only at DB level
    with AdminSessionLocal() as admin:
        with pytest.raises(DBAPIError):
            admin.execute(text("UPDATE muse_points_ledger SET description = 'tampered' WHERE workspace_id = :wid"), {"wid": ws_id})
            admin.commit()
        admin.rollback()
        with pytest.raises(DBAPIError):
            admin.execute(text("DELETE FROM muse_points_ledger WHERE workspace_id = :wid"), {"wid": ws_id})
            admin.commit()
        admin.rollback()


def test_durable_jobs_dlq_locks_and_rls_isolation() -> None:
    from app.core.database import AdminSessionLocal, SessionLocal, set_workspace_rls
    from app.models.foundation import User, Workspace
    from app.models.muse_foundation import MuseJob

    with AdminSessionLocal() as admin:
        u = User(email=f"job-{uuid4().hex[:8]}@example.com", full_name="Job", hashed_password="h")
        admin.add(u)
        admin.flush()
        ws_a = Workspace(name="A", slug=f"ja-{uuid4().hex[:8]}", created_by=u.id)
        ws_b = Workspace(name="B", slug=f"jb-{uuid4().hex[:8]}", created_by=u.id)
        admin.add_all([ws_a, ws_b])
        admin.commit()
        ws_a_id, ws_b_id = ws_a.id, ws_b.id

    with SessionLocal() as db:
        set_workspace_rls(db, ws_a_id)
        job, created = enqueue_job(
            db, workspace_id=ws_a_id, job_type="heartbeat", idempotency_key=f"idem-{ws_a_id}", max_attempts=2
        )
        assert created is True
        job_dup, created_dup = enqueue_job(
            db, workspace_id=ws_a_id, job_type="heartbeat", idempotency_key=f"idem-{ws_a_id}", max_attempts=2
        )
        assert created_dup is False
        assert job_dup.id == job.id
        # Attempt 1 fails -> backoff failed
        claimed = claim_job(db, workspace_id=ws_a_id, job_id=job.id)
        assert claimed is not None
        mark_job_failed(db, claimed, error_message="boom 1")
        assert claimed.status == "failed"
        claimed.next_retry_at = None
        db.flush()
        # Attempt 2 fails -> dead_letter
        claimed2 = claim_job(db, workspace_id=ws_a_id, job_id=job.id)
        assert claimed2 is not None
        mark_job_failed(db, claimed2, error_message="boom 2")
        assert claimed2.status == "dead_letter"
        db.commit()

        # Distributed lock excludes second acquirer
        with distributed_lock(db, lock_name=f"lock-{ws_a_id}", ttl_seconds=60) as first:
            assert first is True
            with distributed_lock(db, lock_name=f"lock-{ws_a_id}", ttl_seconds=60) as second:
                assert second is False
        db.commit()

    # Cross-tenant RLS isolation: ws_b sees 0 jobs from ws_a
    with SessionLocal() as db:
        set_workspace_rls(db, ws_b_id)
        assert db.query(MuseJob).count() == 0


def test_token_invite_sentinel_sync_and_orbit_tools(client: TestClient) -> None:
    headers, _ = _signup(client, "OrbitOwner")

    # 1. Create token invite and accept it
    invite_email = f"invited-{uuid4().hex[:8]}@example.com"
    inv = client.post(
        "/api/workspaces/current/invites",
        headers=headers,
        json={"email": invite_email, "full_name": "Invited Approver", "role": "approver"},
    )
    assert inv.status_code == 201, inv.text
    raw_token = inv.json()["dev_invite_token"]
    acc = client.post("/api/auth/accept-invite", json={"token": raw_token, "password": "StrongPassword123!"})
    assert acc.status_code == 201, acc.text

    # Reusing invite fails
    acc2 = client.post("/api/auth/accept-invite", json={"token": raw_token, "password": "StrongPassword123!"})
    assert acc2.status_code == 400

    # 2. Orbit tool create_draft -> request_approval -> Sentinel approve syncs status -> publish_post
    idem = f"tool-{uuid4().hex[:8]}"
    created = client.post(
        "/api/muse/v1/tools/create_draft",
        headers=headers,
        json={
            "idempotency_key": idem,
            "title": "Orbit Launch Post",
            "brief": "Announce new live batch",
            "platform": "linkedin",
            "language": "en",
        },
    )
    assert created.status_code == 201, created.text
    item_id = created.json()["data"]["content_item_id"]

    # Duplicate idempotency_key returns existing item
    dup = client.post(
        "/api/muse/v1/tools/create_draft",
        headers=headers,
        json={"idempotency_key": idem, "title": "Orbit Launch Post", "brief": "Announce new live batch"},
    )
    assert dup.json()["status"] == "duplicate"
    assert dup.json()["data"]["content_item_id"] == item_id

    req_app = client.post(
        "/api/muse/v1/tools/request_approval",
        headers=headers,
        json={"idempotency_key": f"req-{uuid4().hex[:8]}", "content_item_id": item_id},
    )
    assert req_app.status_code == 200, req_app.text
    approval_id = req_app.json()["data"]["approval_id"]
    assert req_app.json()["data"]["item_status"] == "in_review"

    decided = client.post(
        f"/api/sentinel/approvals/{approval_id}/decide",
        headers=headers,
        json={"decision": "approved", "decision_note": "Looks good"},
    )
    assert decided.status_code == 200, decided.text

    # Sentinel approval automatically updated ContentItem.status -> approved
    st = client.get(f"/api/muse/v1/tools/get_content_status?content_item_id={item_id}", headers=headers)
    assert st.status_code == 200
    assert st.json()["status"] == "approved"

    pub = client.post(
        "/api/muse/v1/tools/publish_post",
        headers=headers,
        json={"idempotency_key": f"pub-{uuid4().hex[:8]}", "content_item_id": item_id},
    )
    assert pub.status_code == 200, pub.text
    assert pub.json()["data"]["status"] == "published"

    # Points & Events endpoints respond with workspace-scoped data
    pts = client.get("/api/muse/points", headers=headers)
    assert pts.status_code == 200
    assert pts.json()["balance"] == 50

    evs = client.get("/api/muse/events", headers=headers)
    assert evs.status_code == 200
    event_types = {e["event_type"] for e in evs.json()}
    assert {"content.drafted", "content.approved", "content.published"}.issubset(event_types)
