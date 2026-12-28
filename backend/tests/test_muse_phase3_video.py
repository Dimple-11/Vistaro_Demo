"""Phase 3 Muse Video tests: Attention Wizard 5-stage gating, Clone a Reel, AI Video clips,
Points hold/commit/refund on failed jobs, and HMAC webhook verification/idempotency.
"""
from __future__ import annotations

import json
import time
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import settings
from app.integrations.video_engine import sign_webhook_payload, verify_webhook_signature
from app.services.points import grant_points


def _signup(client: TestClient, label: str) -> tuple[dict[str, str], str]:
    email = f"p3-{uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/auth/signup",
        json={"email": email, "full_name": label, "password": "Password123!", "workspace_name": f"{label} WS"},
    )
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    ws_id = client.get("/api/workspaces", headers=headers).json()[0]["id"]
    headers["X-Workspace-Id"] = ws_id
    return headers, ws_id


def test_webhook_hmac_signature_and_replay_check() -> None:
    raw = b'{"job_id":"eng-1","status":"completed"}'
    now_ts = str(int(time.time()))
    sig = sign_webhook_payload("test-secret", now_ts, raw)

    assert verify_webhook_signature(secret="test-secret", timestamp=now_ts, signature=sig, raw_body=raw) is True
    assert verify_webhook_signature(secret="wrong-secret", timestamp=now_ts, signature=sig, raw_body=raw) is False
    assert verify_webhook_signature(secret="test-secret", timestamp=now_ts, signature=sig, raw_body=b"tampered") is False
    stale_ts = str(int(time.time()) - 600)
    stale_sig = sign_webhook_payload("test-secret", stale_ts, raw)
    assert verify_webhook_signature(secret="test-secret", timestamp=stale_ts, signature=stale_sig, raw_body=raw) is False


def test_attention_wizard_end_to_end_clone_reel_and_refund_on_failure(client: TestClient) -> None:
    headers, ws_id = _signup(client, "VideoOwner")

    # Top up Points so workspace can run audio (10) + render (40) + clip (30)
    from app.core.database import AdminSessionLocal
    with AdminSessionLocal() as db:
        grant_points(db, workspace_id=ws_id, amount=100, description="Phase 3 test grant")
        db.commit()

    # Engine health check (mock mode)
    health = client.get("/api/muse/video/engine/health", headers=headers)
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # 1. Create Attention Wizard project
    proj = client.post(
        "/api/muse/video/projects",
        headers=headers,
        json={"title": "Physics Hooks", "topic": "Newton laws made easy", "format_type": "short", "language": "en"},
    )
    assert proj.status_code == 201, proj.text
    pid = proj.json()["id"]

    # Gate enforced: cannot generate audio before approving Script
    blocked = client.post(f"/api/muse/video/projects/{pid}/audio/generate", headers=headers)
    assert blocked.status_code == 409

    # Approve Script -> Generate Audio (10 pts) -> Approve Audio -> Approve Scene
    assert client.post(f"/api/muse/video/projects/{pid}/script/approve", headers=headers).status_code == 200
    aud = client.post(f"/api/muse/video/projects/{pid}/audio/generate", headers=headers)
    assert aud.status_code == 200 and aud.json()["word_timings_count"] > 0
    assert client.post(f"/api/muse/video/projects/{pid}/audio/approve", headers=headers).status_code == 200
    assert client.post(f"/api/muse/video/projects/{pid}/scene/approve", headers=headers).status_code == 200

    # Failure injection: failed render MUST refund Points
    pts_before_fail = client.get("/api/muse/points", headers=headers).json()["balance"]
    failed_render = client.post(f"/api/muse/video/projects/{pid}/reel/render", headers=headers, json={"simulate_failure": True})
    assert failed_render.status_code == 502
    pts_after_fail = client.get("/api/muse/points", headers=headers).json()["balance"]
    assert pts_after_fail == pts_before_fail

    # Successful render -> commit Points -> emit video.render_completed -> approve -> distribute
    rend = client.post(f"/api/muse/video/projects/{pid}/reel/render", headers=headers)
    assert rend.status_code == 200 and rend.json()["render_status"] == "completed"
    pts_after_render = client.get("/api/muse/points", headers=headers).json()["balance"]
    assert pts_after_render == pts_before_fail - 40

    assert client.post(f"/api/muse/video/projects/{pid}/reel/approve", headers=headers).status_code == 200
    dist = client.post(f"/api/muse/video/projects/{pid}/distribute", headers=headers)
    assert dist.status_code == 200 and dist.json()["content_item_id"]

    evs = client.get("/api/muse/events", headers=headers).json()
    assert any(e["event_type"] == "video.render_completed" for e in evs)

    # 2. Clone a Reel blueprint (reuses beat structure only)
    cloned = client.post(
        "/api/muse/video/clone-reel",
        headers=headers,
        json={
            "title": "Cloned Optics Hook",
            "topic": "Snell's law explained simply",
            "blueprint_id": "bp-123",
            "blueprint_beats": [{"role": "Hook"}, {"role": "Myth"}, {"role": "Truth"}, {"role": "CTA"}],
        },
    )
    assert cloned.status_code == 201
    assert [b["role"] for b in cloned.json()["beats"]] == ["Hook", "Myth", "Truth", "CTA"]

    # 3. AI Video clip (fal.ai Wan) + failed clip refunds Points
    pts_before_clip = client.get("/api/muse/points", headers=headers).json()["balance"]
    clip_fail = client.post(
        "/api/muse/video/clips",
        headers=headers,
        json={"prompt": "Slow motion prism rainbow", "model_key": "wan", "duration_seconds": 5, "simulate_failure": True},
    )
    assert clip_fail.status_code == 502
    assert client.get("/api/muse/points", headers=headers).json()["balance"] == pts_before_clip

    clip_ok = client.post(
        "/api/muse/video/clips",
        headers=headers,
        json={"prompt": "Slow motion prism rainbow", "model_key": "wan", "duration_seconds": 5},
    )
    assert clip_ok.status_code == 201 and clip_ok.json()["status"] == "completed"
    assert client.get("/api/muse/points", headers=headers).json()["balance"] == pts_before_clip - 30


def test_engine_webhook_rejects_bad_sig_and_is_idempotent(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "MUSE_VIDEO_ENGINE_WEBHOOK_SECRET", "whsec-test-123")
    raw = json.dumps({"job_id": "mock-reel-nonexistent", "status": "completed"}).encode("utf-8")

    bad = client.post("/api/muse/video/webhooks/engine", content=raw, headers={"X-Muse-Timestamp": str(int(time.time())), "X-Muse-Signature": "sha256=bad"})
    assert bad.status_code == 401

    ts = str(int(time.time()))
    sig = sign_webhook_payload("whsec-test-123", ts, raw)
    hdrs = {"Content-Type": "application/json", "X-Muse-Timestamp": ts, "X-Muse-Signature": sig, "X-Muse-Event-Id": f"ev-{uuid4().hex[:8]}"}
    ok1 = client.post("/api/muse/video/webhooks/engine", content=raw, headers=hdrs)
    assert ok1.status_code == 200 and ok1.json()["status"] == "accepted"
    ok2 = client.post("/api/muse/video/webhooks/engine", content=raw, headers=hdrs)
    assert ok2.status_code == 200 and ok2.json()["status"] == "duplicate"
