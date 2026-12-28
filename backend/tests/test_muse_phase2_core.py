"""Phase 2 Muse tests: SSRF fetcher, brand validator, similarity check, real LLM output wiring,
onboarding, sub-brands/voices, Studio (batch/pack/clone/images), campaigns, Autopilot, Calendar,
and unified social publisher (LinkedIn & X).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents import muse_agent
from app.services.brand_validator import check_originality, find_forbidden_phrases, validate_against_voice
from app.services.safe_fetch import SafeFetchError, build_seo_snapshot, extract_page, safe_fetch_html, validate_public_url


# ---------------------------------------------------------------------------
# Unit tests (no DB required)
# ---------------------------------------------------------------------------

def test_ssrf_blocks_private_loopback_metadata_and_schemes() -> None:
    for bad in (
        "file:///etc/passwd",
        "ftp://example.com/data",
        "http://127.0.0.1/admin",
        "http://localhost:8000/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/",
        "http://[::1]/",
    ):
        with pytest.raises(SafeFetchError):
            validate_public_url(bad)

    # DNS resolving to private IP is blocked
    with pytest.raises(SafeFetchError):
        validate_public_url("https://evil.example.com", resolver=lambda _h: ["10.20.30.40"])

    # Public IP passes
    assert validate_public_url("https://example.com", resolver=lambda _h: ["93.184.216.34"]) == "https://example.com"


def test_safe_fetch_blocks_redirect_to_internal_and_respects_robots_and_size() -> None:
    def redirect_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if request.url.host == "public.example":
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data"})
        return httpx.Response(200, text="secret")

    def fake_dns(host: str) -> list[str]:
        return ["93.184.216.34"] if host == "public.example" else ["169.254.169.254"]

    with pytest.raises(SafeFetchError, match="private|reserved|link"):
        safe_fetch_html(
            "https://public.example/start",
            resolver=fake_dns,
            transport=httpx.MockTransport(redirect_handler),
        )

    def robots_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx.Response(200, text="<html><body>Hi</body></html>", headers={"Content-Type": "text/html"})

    with pytest.raises(SafeFetchError, match="robots.txt"):
        safe_fetch_html(
            "https://public.example/private/page",
            resolver=lambda _h: ["93.184.216.34"],
            transport=httpx.MockTransport(robots_handler),
        )

    def big_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(
            200,
            text="A" * 5000,
            headers={"Content-Type": "text/html", "Content-Length": "5000"},
        )

    with pytest.raises(SafeFetchError, match="byte safety limit"):
        safe_fetch_html(
            "https://public.example/huge",
            max_bytes=1024,
            resolver=lambda _h: ["93.184.216.34"],
            transport=httpx.MockTransport(big_handler),
        )


def test_html_extraction_and_seo_snapshot() -> None:
    html = """
    <html>
      <head>
        <title>Asha Science — Clear Concept Classes</title>
        <meta name="description" content="Live Class 10 Science coaching." />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <link rel="canonical" href="https://ashascience.example/" />
        <script type="application/ld+json">{"@type": "Organization"}</script>
      </head>
      <body>
        <h1>Master Class 10 Science</h1>
        <p>Clear explanations and quizzes.</p>
        <img src="/a.png" alt="" />
        <a href="/courses">Courses</a>
        <a href="https://other.example/out">External</a>
      </body>
    </html>
    """
    page = extract_page("https://ashascience.example/", 200, html)
    assert page.title.startswith("Asha Science")
    assert page.h1_headings == ["Master Class 10 Science"]
    assert page.has_json_ld is True
    assert page.internal_links == ["https://ashascience.example/courses"]
    seo = build_seo_snapshot([page])
    assert seo["has_canonical"] is True
    assert any("alt text" in issue for issue in seo["issues"])


def test_forbidden_phrase_validator_and_originality_guard() -> None:
    assert find_forbidden_phrases("Guaranteed marks hack for students!", ["guaranteed", "hack"]) == ["guaranteed", "hack"]
    assert find_forbidden_phrases("We hackathons build apps", ["hack"]) == []  # word boundary respected

    res = validate_against_voice(
        "Get clarity with our guaranteed shortcut.",
        preferred_phrases=["clarity"],
        forbidden_phrases=["guaranteed", "shortcut"],
    )
    assert res.passed is False
    assert set(res.violations) == {"guaranteed", "shortcut"}
    assert res.matched_preferred == ["clarity"]
    assert res.score < 60

    is_orig_copy, sim_copy = check_originality("Build trust by teaching clearly every single week.", "Build trust by teaching clearly every single week.")
    assert is_orig_copy is False and sim_copy > 0.9

    is_orig_fresh, sim_fresh = check_originality(
        "Build trust by teaching clearly every single week.",
        "Founders earn loyalty when they ship honest product updates and answer tough customer questions.",
    )
    assert is_orig_fresh is True and sim_fresh < 0.3


def test_muse_agent_uses_live_llm_output_and_sanitizes_forbidden(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_generate(**kwargs):
        calls.append(kwargs.get("task", ""))
        if len(calls) == 1:
            return SimpleNamespace(
                content="Try this guaranteed shortcut for Science revision.",
                provider="openai",
                model="openai/gpt-4o",
                is_simulated=False,
            )
        return SimpleNamespace(
            content="Follow this clear step-by-step plan for Science revision.",
            provider="openai",
            model="openai/gpt-4o",
            is_simulated=False,
        )

    monkeypatch.setattr(muse_agent.llm_gateway, "generate", fake_generate)
    draft = muse_agent.generate_content_draft(
        None,
        workspace_id=None,
        brief="Science revision",
        content_type="post",
        language="en",
        platform="linkedin",
        words_to_avoid=["guaranteed", "shortcut"],
    )
    assert draft["is_simulated"] is False
    assert "step-by-step" in draft["body"]
    assert draft["forbidden_violations"] == []
    assert calls == ["content_draft", "content_draft_sanitize"]


# ---------------------------------------------------------------------------
# Full DB + API integration tests (requires Postgres w/ migration 0010)
# ---------------------------------------------------------------------------

def _signup(client: TestClient, label: str) -> dict[str, str]:
    email = f"p2-{uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/auth/signup",
        json={"email": email, "full_name": label, "password": "Password123!", "workspace_name": f"{label} WS"},
    )
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    ws_id = client.get("/api/workspaces", headers=headers).json()[0]["id"]
    headers["X-Workspace-Id"] = ws_id
    return headers


def test_phase2_end_to_end_brands_studio_campaigns_autopilot_calendar_social(client: TestClient) -> None:
    headers = _signup(client, "Phase2Owner")

    # 1. Sub-brand & versioned per-language voices
    sb = client.post("/api/muse/brands", headers=headers, json={"name": "Science Batch", "description": "Class 10"})
    assert sb.status_code == 201, sb.text
    sb_id = sb.json()["id"]

    v1 = client.post(
        f"/api/muse/brands/{sb_id}/voices",
        headers=headers,
        json={"language": "en", "tone": "Calm teacher", "preferred_phrases": ["clarity"], "forbidden_phrases": ["guaranteed"]},
    )
    assert v1.status_code == 201 and v1.json()["version"] == 1
    v2 = client.post(
        f"/api/muse/brands/{sb_id}/voices",
        headers=headers,
        json={"language": "en", "tone": "Warm mentor", "preferred_phrases": ["clarity"], "forbidden_phrases": ["guaranteed", "hack"]},
    )
    assert v2.status_code == 201 and v2.json()["version"] == 2

    # 2. Content generation, batch, 6-channel pack, Clone a Post
    single = client.post(
        "/api/muse/generate",
        headers=headers,
        json={"title": "LinkedIn Launch", "brief": "New Physics workshop", "platform": "linkedin", "content_type": "post", "sub_brand_id": sb_id},
    )
    assert single.status_code == 201, single.text
    assert single.json()["voice_profile_version"] == 2

    batch = client.post(
        "/api/muse/generate/batch",
        headers=headers,
        json={"ideas": ["Idea One", "Idea Two"], "platform": "x", "language": "en"},
    )
    assert batch.status_code == 201 and len(batch.json()) == 2

    pack = client.post("/api/muse/generate/pack", headers=headers, json={"brief": "Board exam calm prep", "language": "en"})
    assert pack.status_code == 201 and len(pack.json()) == 6

    cloned = client.post(
        "/api/muse/studio/clone",
        headers=headers,
        json={
            "reference_text": "Everyone thinks growth requires huge ad budgets. In reality, writing one honest weekly lesson beats ten generic ads.",
            "topic_override": "teaching science concepts clearly",
            "platform": "linkedin",
        },
    )
    assert cloned.status_code == 201, cloned.text
    assert cloned.json()["is_original"] is True

    # 3. AI Image generation deducts Points atomically via hold -> commit
    pts_before = client.get("/api/muse/points", headers=headers).json()["balance"]
    img = client.post("/api/muse/images/generate", headers=headers, json={"prompt": "Minimalist desk with physics notes", "model_key": "flux"})
    assert img.status_code == 201, img.text
    assert img.json()["points_cost"] == 5
    pts_after = client.get("/api/muse/points", headers=headers).json()["balance"]
    assert pts_after == pts_before - 5

    # 4. Campaign creation -> approve -> cadence schedule
    camp = client.post(
        "/api/muse/campaigns",
        headers=headers,
        json={"name": "Optics Series", "description": "Master light chapters", "channel": "linkedin", "post_count": 2, "grounding_text": "Reflection follows angle of incidence equals angle of reflection."},
    )
    assert camp.status_code == 201, camp.text
    c_items = camp.json()["items"]
    assert len(c_items) == 2

    # 5. Autopilot enforces plan cap (free = 1/day) and creates 'in_review' drafts ONLY
    ap = client.post(
        "/api/muse/autopilot",
        headers=headers,
        json={"name": "Daily LI", "channel": "linkedin", "theme": "Exam clarity tips", "daily_post_count": 5},
    )
    assert ap.status_code == 201, ap.text
    assert ap.json()["daily_post_count"] == 1  # capped to free plan
    ap_id = ap.json()["id"]
    run1 = client.post(f"/api/muse/autopilot/{ap_id}/run-now", headers=headers)
    assert run1.status_code == 200 and run1.json()["drafts_created"] == 1
    ap_item_id = run1.json()["content_item_ids"][0]
    ap_item = client.get("/api/muse/items", headers=headers).json()
    matched = next(i for i in ap_item if i["id"] == ap_item_id)
    assert matched["status"] == "in_review"  # NEVER auto-published

    # 6. Connect simulated LinkedIn account -> approve -> schedule -> publish -> verify Calendar
    conn = client.post(
        "/api/muse/connections/demo-connect",
        headers=headers,
        json={"platform": "linkedin", "account_type": "personal", "account_name": "Asha LinkedIn (Sim)"},
    )
    assert conn.status_code == 201, conn.text
    assert conn.json()["is_simulated"] is True

    sub = client.post(f"/api/muse/items/{single.json()['id']}/submit-review", headers=headers)
    assert sub.status_code == 200
    approval_id = sub.json()["approval_id"]
    assert client.post(f"/api/sentinel/approvals/{approval_id}/decide", headers=headers, json={"decision": "approved"}).status_code == 200

    when = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    sched = client.post(f"/api/muse/items/{single.json()['id']}/schedule", headers=headers, json={"scheduled_for": when})
    assert sched.status_code == 200 and sched.json()["status"] == "scheduled"

    cal = client.get("/api/muse/calendar", headers=headers)
    assert cal.status_code == 200
    assert cal.json()["timezone"] == "Asia/Kolkata"
    assert any(e["id"] == single.json()["id"] for e in cal.json()["events"])

    pub = client.post(f"/api/muse/items/{single.json()['id']}/publish", headers=headers)
    assert pub.status_code == 200, pub.text
    assert pub.json()["item"]["status"] == "published"
    assert pub.json()["item"]["external_post_id"].startswith("sim-li-")

    # 7. CMO Plan & chat
    plan = client.get("/api/muse/cmo/plan", headers=headers)
    assert plan.status_code == 200
    assert "not a self-learning model" in plan.json()["label"]
    chat = client.post("/api/muse/cmo/chat", headers=headers, json={"message": "What should I post this week?"})
    assert chat.status_code == 200
    assert chat.json()["assistant_message"]["role"] == "assistant"

    # 8. Comments & Cancel lifecycle
    cm = client.post(f"/api/muse/items/{c_items[0]['id']}/comments", headers=headers, json={"body": "Tighten the CTA"})
    assert cm.status_code == 201
    canc = client.post(f"/api/muse/items/{c_items[1]['id']}/cancel", headers=headers)
    assert canc.status_code == 200 and canc.json()["status"] == "cancelled"

    # 9. Cross-tenant isolation: Workspace B sees 0 brands/campaigns/connections from Workspace A
    headers_b = _signup(client, "IsolatedB")
    assert client.get("/api/muse/brands", headers=headers_b).json() == []
    assert client.get("/api/muse/campaigns", headers=headers_b).json() == []
    assert client.get("/api/muse/connections", headers=headers_b).json() == []
