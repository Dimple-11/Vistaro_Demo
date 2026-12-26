from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.database import AdminSessionLocal, SessionLocal, set_workspace_rls


def _signup_user(client: TestClient, email: str, workspace_name: str) -> dict:
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "full_name": "Test Owner",
            "password": "Password123!",
            "workspace_name": workspace_name,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_health_and_products(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    p = client.get("/api/products")
    assert p.status_code == 200
    data = p.json()
    assert len(data["products"]) == 7
    keys = {item["key"] for item in data["products"]}
    assert keys == {"orbit", "clarity", "muse", "lead_master", "store_manager", "pulse", "sentinel"}


def test_auth_lifecycle_and_logout_revocation(client: TestClient) -> None:
    email = f"owner-{uuid4().hex[:8]}@example.com"
    tokens = _signup_user(client, email, "Lifecycle Studio")
    access = tokens["access_token"]
    refresh = tokens["refresh_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["email"] == email

    ref = client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert ref.status_code == 200
    new_access = ref.json()["access_token"]

    # Old refresh token was rotated/revoked
    ref_again = client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert ref_again.status_code == 401

    out = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {new_access}"},
        json={"refresh_token": ref.json()["refresh_token"]},
    )
    assert out.status_code == 204

    me_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_access}"})
    assert me_after.status_code == 401


def test_rbac_and_workspace_isolation(client: TestClient) -> None:
    owner_a_email = f"ownera-{uuid4().hex[:8]}@example.com"
    tokens_a = _signup_user(client, owner_a_email, "Workspace Alpha")
    headers_a = {"Authorization": f"Bearer {tokens_a['access_token']}"}

    ws_a_list = client.get("/api/workspaces", headers=headers_a).json()
    ws_a_id = ws_a_list[0]["id"]
    headers_a["X-Workspace-Id"] = ws_a_id

    # Invite viewer and editor into Workspace Alpha
    viewer_email = f"viewer-{uuid4().hex[:8]}@example.com"
    r_inv_v = client.post(
        "/api/workspaces/current/members",
        headers=headers_a,
        json={"email": viewer_email, "full_name": "Viewer User", "role": "viewer", "temporary_password": "VistaroDemo123!"},
    )
    assert r_inv_v.status_code == 201, r_inv_v.text

    editor_email = f"editor-{uuid4().hex[:8]}@example.com"
    r_inv_e = client.post(
        "/api/workspaces/current/members",
        headers=headers_a,
        json={"email": editor_email, "full_name": "Editor User", "role": "editor", "temporary_password": "VistaroDemo123!"},
    )
    assert r_inv_e.status_code == 201, r_inv_e.text

    # Login as Viewer -> cannot save onboarding or invite members
    v_tokens = client.post("/api/auth/login", json={"email": viewer_email, "password": "VistaroDemo123!"}).json()
    v_headers = {"Authorization": f"Bearer {v_tokens['access_token']}", "X-Workspace-Id": ws_a_id}

    v_onboard = client.post(
        "/api/workspaces/current/onboarding",
        headers=v_headers,
        json={
            "business_type": "Educator",
            "description": "Science classes",
            "audience": "Students",
            "offerings": "Live courses",
            "brand_tone": "Friendly",
        },
    )
    assert v_onboard.status_code == 403

    # Login as Editor -> cannot invite members (owner-only)
    e_tokens = client.post("/api/auth/login", json={"email": editor_email, "password": "VistaroDemo123!"}).json()
    e_headers = {"Authorization": f"Bearer {e_tokens['access_token']}", "X-Workspace-Id": ws_a_id}
    e_invite = client.post(
        "/api/workspaces/current/members",
        headers=e_headers,
        json={"email": "someone@example.com", "full_name": "Someone", "role": "viewer"},
    )
    assert e_invite.status_code == 403

    # Owner B in Workspace Beta cannot access Workspace Alpha
    owner_b_email = f"ownerb-{uuid4().hex[:8]}@example.com"
    tokens_b = _signup_user(client, owner_b_email, "Workspace Beta")
    b_cross_headers = {"Authorization": f"Bearer {tokens_b['access_token']}", "X-Workspace-Id": ws_a_id}
    cross_resp = client.get("/api/workspaces/current", headers=b_cross_headers)
    assert cross_resp.status_code == 403


def test_rls_and_append_only_audit_at_db_level() -> None:
    ws1 = str(uuid4())
    ws2 = str(uuid4())
    user_id = str(uuid4())

    with AdminSessionLocal() as admin:
        admin.execute(
            text(
                "INSERT INTO users (id, email, full_name, hashed_password, is_active, created_at, updated_at) "
                "VALUES (:id, :email, 'RLS User', 'hash', true, now(), now())"
            ),
            {"id": user_id, "email": f"rls-{ws1[:8]}@example.com"},
        )
        for wid, slug in [(ws1, f"rls1-{ws1[:8]}"), (ws2, f"rls2-{ws2[:8]}")]:
            admin.execute(
                text(
                    "INSERT INTO workspaces (id, name, slug, created_by, onboarding_completed, onboarding_data, kill_switch_active, created_at, updated_at) "
                    "VALUES (:id, 'WS', :slug, :uid, false, '{}'::json, false, now(), now())"
                ),
                {"id": wid, "slug": slug, "uid": user_id},
            )
        admin.execute(
            text(
                "INSERT INTO audit_events (id, workspace_id, actor_type, actor_id, event_type, resource_type, details, created_at) "
                "VALUES (:id, :wid, 'system', 'test', 'rls.check', 'workspace', '{}'::json, now())"
            ),
            {"id": str(uuid4()), "wid": ws1},
        )
        admin.commit()

    # App DB role vistaro_app bound to ws2 must see 0 audit_events from ws1
    with SessionLocal() as db:
        set_workspace_rls(db, ws2)
        count = db.execute(text("SELECT count(*) FROM audit_events")).scalar_one()
        assert count == 0

    # Audit events cannot be updated or deleted even by admin
    with AdminSessionLocal() as admin:
        with pytest.raises(DBAPIError):
            admin.execute(text("UPDATE audit_events SET event_type = 'tampered' WHERE workspace_id = :wid"), {"wid": ws1})
            admin.commit()
        admin.rollback()

        with pytest.raises(DBAPIError):
            admin.execute(text("DELETE FROM audit_events WHERE workspace_id = :wid"), {"wid": ws1})
            admin.commit()
        admin.rollback()
