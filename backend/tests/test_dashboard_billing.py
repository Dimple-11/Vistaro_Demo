from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import AdminSessionLocal
from app.models.foundation import Workspace


def test_connected_dashboard_and_demo_token_packages(client: TestClient) -> None:
    email = f"billing-{uuid4().hex[:8]}@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "full_name": "Billing Owner",
            "password": "Password123!",
            "workspace_name": "Billing Dashboard Test",
        },
    )
    assert signup.status_code == 201, signup.text
    headers = {"Authorization": f"Bearer {signup.json()['access_token']}"}
    workspace = client.get("/api/workspaces", headers=headers).json()[0]
    headers["X-Workspace-Id"] = workspace["id"]

    for index in range(2):
        lead = client.post(
            "/api/leads",
            headers=headers,
            json={
                "name": f"Dashboard Lead {index}",
                "email": f"dashboard-lead-{index}-{uuid4().hex[:6]}@example.com",
                "source": "dashboard-test",
                "consent_given": True,
            },
        )
        assert lead.status_code == 201, lead.text

    dashboard = client.get("/api/dashboard/overview", headers=headers)
    assert dashboard.status_code == 200, dashboard.text
    assert {product["key"] for product in dashboard.json()["products"]} == {
        "orbit",
        "clarity",
        "muse",
        "lead_master",
        "store_manager",
        "pulse",
        "sentinel",
    }
    for path in (
        "/api/clarity/brand-profile",
        "/api/lens/brand-profile",
        "/api/muse/items",
        "/api/dream/items",
        "/api/pulse/experiments",
        "/api/engagement/experiments",
    ):
        response = client.get(path, headers=headers)
        assert response.status_code == 200, f"{path}: {response.text}"

    lead_summary = next(item for item in dashboard.json()["products"] if item["key"] == "lead_master")
    assert lead_summary["metric"] == 2

    billing = client.get("/api/billing/overview", headers=headers)
    assert billing.status_code == 200, billing.text
    assert billing.json()["token_balance"] == 25_000

    with AdminSessionLocal() as db:
        db.query(Workspace).filter(Workspace.id == workspace["id"]).update({"token_balance": 0})
        db.commit()

    plan_request = {
        "title": "Generate a demo plan",
        "target_metric": "qualified_leads",
        "target_value": 5,
        "deadline_days": 7,
    }
    exhausted = client.post("/api/orbit/plan", headers=headers, json=plan_request)
    assert exhausted.status_code == 402

    package = client.post("/api/billing/packages/starter/purchase", headers=headers)
    assert package.status_code == 200, package.text
    assert package.json()["token_balance"] == 100_000
    assert package.json()["simulated"] is True

    generated = client.post("/api/orbit/plan", headers=headers, json=plan_request)
    assert generated.status_code == 200, generated.text
    after_generation = client.get("/api/billing/overview", headers=headers).json()
    assert 0 < after_generation["token_balance"] < 100_000

    memory = client.post(
        "/api/memory",
        headers=headers,
        json={"title": "Usage tracking", "content": "Embeddings consume demo tokens too."},
    )
    assert memory.status_code == 201, memory.text
    updated_billing = client.get("/api/billing/overview", headers=headers).json()
    assert 0 < updated_billing["token_balance"] < 100_000
    assert updated_billing["credits_consumed_total"] > 0
    assert any(item["transaction_type"] == "usage" for item in updated_billing["transactions"])
    assert any(item["operation"] == "embedding" for item in updated_billing["usage_records"])
