"""Seed & reset script for fictional demo workspace 'Asha's Science Classroom'
plus a second workspace 'Rohan's Bakery Studio' to prove RLS tenant isolation.

Usage (from /backend with PostgreSQL running):
    python -m app.services.seed_demo
    python -m app.services.seed_demo --reset
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import text

from app.core.credits import initialize_demo_credits
from app.core.database import AdminSessionLocal
from app.core.security import hash_password
from app.services.points import initialize_workspace_points
from app.gateway.tools import compute_content_hash
from app.models.core_engine import (
    Booking,
    BrandProfile,
    Campaign,
    ContentItem,
    Lead,
    PilotMeasurement,
    VisibilityPrompt,
    VisibilityRun,
)
from app.models.foundation import Approval, Membership, User, Workspace
from app.models.p1 import (
    Competitor,
    CompetitorSnapshot,
    Experiment,
    ExperimentVariant,
    FaqEntry,
    Invoice,
    Order,
    Product,
    SocialMetric,
)

DEMO_PASSWORD = "VistaroDemo123!"

DEMO_USERS = [
    ("asha@vistaro.demo", "Asha Verma", "owner"),
    ("neha@vistaro.demo", "Neha Kapoor", "editor"),
    ("vikram@vistaro.demo", "Vikram Joshi", "approver"),
    ("meera@vistaro.demo", "Meera Nair", "viewer"),
]


def _seed() -> None:
    now = datetime.now(timezone.utc)
    with AdminSessionLocal() as db:
        existing_ws = db.query(Workspace).filter(Workspace.slug == "ashas-science-classroom").first()
        if existing_ws:
            print("Demo workspace already exists. Run with --reset to recreate.")
            return

        # 1. Create demo users
        users: dict[str, User] = {}
        for email, name, _role in DEMO_USERS:
            u = db.query(User).filter(User.email == email).first()
            if not u:
                u = User(email=email, full_name=name, hashed_password=hash_password(DEMO_PASSWORD))
                db.add(u)
                db.flush()
            users[email] = u

        # 2. Primary demo workspace: Asha's Science Classroom
        ws = Workspace(
            name="Asha's Science Classroom",
            slug="ashas-science-classroom",
            created_by=users["asha@vistaro.demo"].id,
            onboarding_completed=True,
            onboarding_data={
                "business_type": "Online Educator",
                "description": "Live Class 8-10 Science classes and YouTube concept lessons in English & Hinglish.",
                "audience": "Class 8-10 students and parents in India",
                "offerings": "Class 10 Board Batch, Foundation Science Lab Kit",
                "brand_tone": "Warm, clear, encouraging",
                "colors": ["#1E3A5F", "#EC4899"],
                "goals": ["Get 50 qualified leads this month"],
                "tools_currently_used": ["YouTube", "WhatsApp", "Google Sheets"],
                "monthly_tool_spend_inr": 3500,
                "weekly_coordination_hours": 10,
            },
        )
        db.add(ws)
        db.flush()
        initialize_demo_credits(db, ws)
        initialize_workspace_points(db, ws, plan_code="free")

        for email, _name, role in DEMO_USERS:
            db.add(Membership(user_id=users[email].id, workspace_id=ws.id, role=role))

        # 3. Second isolated workspace: Rohan's Bakery Studio
        rohan_u = db.query(User).filter(User.email == "rohan@vistaro.demo").first()
        if not rohan_u:
            rohan_u = User(email="rohan@vistaro.demo", full_name="Rohan Mehta", hashed_password=hash_password(DEMO_PASSWORD))
            db.add(rohan_u)
            db.flush()
        ws2 = Workspace(
            name="Rohan's Bakery Studio",
            slug="rohans-bakery-studio",
            created_by=rohan_u.id,
            onboarding_completed=True,
            onboarding_data={"business_type": "Small Business", "description": "Custom cakes and weekend baking workshops."},
        )
        db.add(ws2)
        db.flush()
        initialize_demo_credits(db, ws2)
        initialize_workspace_points(db, ws2, plan_code="free")
        db.add(Membership(user_id=rohan_u.id, workspace_id=ws2.id, role="owner"))

        # 4. Brand Profile
        db.add(
            BrandProfile(
                workspace_id=ws.id,
                version=1,
                is_approved=True,
                approved_by=users["asha@vistaro.demo"].id,
                mission="Make Class 10 Science genuinely clear and stress-free.",
                audience="Class 8-10 students and parents across India",
                voice="Warm, clear, encouraging, zero hype",
                words_to_use=["live", "interactive", "concept clarity", "doubt solving"],
                words_to_avoid=["guaranteed", "shortcut", "hack"],
                colors=["#1E3A5F", "#EC4899"],
                fonts=["Inter"],
            )
        )

        # 5. Campaign
        camp = Campaign(
            workspace_id=ws.id,
            name="Class 10 Board Prep Batch — Jan Launch",
            channel="multi",
            status="active",
            tracking_code="asha-board-jan",
        )
        db.add(camp)
        db.flush()

        # 6. Products (1 low-seat alert)
        course1 = Product(workspace_id=ws.id, name="Class 10 Board Science Batch", sku="CLS10-SCI", category="course", price_inr=2999, stock_qty=4, low_stock_threshold=5, description="Live interactive classes with weekly tests.")
        course2 = Product(workspace_id=ws.id, name="Class 9 Foundation Physics", sku="CLS9-PHY", category="course", price_inr=1999, stock_qty=18, low_stock_threshold=5, description="Build strong basics before Class 10.")
        db.add_all([course1, course2])
        db.flush()

        # 7. Content items (8 items) + pending approval
        for i in range(1, 9):
            title = f"Class 10 Science Tip #{i}"
            body = f"Concept clarity tip #{i}: understand the diagram before memorizing formulas. Join our live batch!"
            db.add(
                ContentItem(
                    workspace_id=ws.id,
                    campaign_id=camp.id,
                    title=title,
                    content_type="post" if i % 2 == 0 else "video_script",
                    language="hinglish" if i % 2 == 0 else "en",
                    platform="instagram" if i % 2 == 0 else "youtube",
                    body=body,
                    status="published" if i <= 4 else "draft",
                    brand_check_score=86,
                    content_hash=compute_content_hash({"title": title, "body": body}),
                    tracking_link=f"/lead-form/{ws.slug}?src=instagram&ref={camp.tracking_code}",
                    is_simulated=True,
                )
            )
        db.add(
            Approval(
                workspace_id=ws.id,
                agent_name="Muse Content Agent",
                tool_name="publish_content",
                action_type="publish",
                channel="instagram",
                risk_level="high",
                status="pending",
                payload={"title": "Jan Batch Announcement Reel", "body": "Class 10 Boards coming up! Free demo this Sunday — reserve your seat."},
                content_hash=compute_content_hash({"title": "Jan Batch Announcement Reel"}),
            )
        )

        # 8. Leads (20 leads at varied stages) + order + booking
        stages = ["new", "contacted", "qualified", "booked", "won"]
        first_lead = None
        for i in range(1, 21):
            lead = Lead(
                workspace_id=ws.id,
                campaign_id=camp.id,
                name=f"Demo Student {i}",
                email=f"student{i}@example.com",
                phone=f"+9198765000{i:02d}",
                source="instagram" if i % 2 == 0 else "youtube",
                tracking_code=camp.tracking_code,
                stage=stages[i % len(stages)],
                score=55 + (i * 2) % 45,
                score_explanation=["Demo data seeded for prototype walkthrough."],
                consent_given=True,
            )
            db.add(lead)
            db.flush()
            if i == 1:
                first_lead = lead

        if first_lead:
            db.add(Order(workspace_id=ws.id, order_number="ORD-DEMO01", lead_id=first_lead.id, campaign_id=camp.id, buyer_name=first_lead.name, buyer_email=first_lead.email or "student1@example.com", total_inr=2999, status="confirmed", is_simulated=True))
            db.add(Booking(workspace_id=ws.id, lead_id=first_lead.id, slot_start=now + timedelta(days=2), slot_end=now + timedelta(days=2, minutes=30), status="confirmed", notes="Demo class walkthrough"))

        # 9. Competitor, Overdue Invoice, FAQs, AI Visibility, Experiment, Social Metrics, Pilot Baseline
        comp = Competitor(workspace_id=ws.id, name="TopRank Academy", website="https://example.org", last_price_inr=3499)
        db.add(comp)
        db.flush()
        db.add(CompetitorSnapshot(workspace_id=ws.id, competitor_id=comp.id, price_inr=3499, campaign_note="Board crash course promo", price_changed=True, muse_idea="Highlight live doubt solving vs pre-recorded crash courses."))

        db.add(Invoice(workspace_id=ws.id, invoice_number="INV-DEMO01", customer_name="Sharma Family", customer_email="sharma@example.com", amount_inr=2999, due_date=now - timedelta(days=7), status="overdue"))
        db.add(FaqEntry(workspace_id=ws.id, question="What is the refund policy?", answer="Full refund within 7 days of enrolling, no questions asked.", is_approved=True))
        db.add(FaqEntry(workspace_id=ws.id, question="Are classes live or recorded?", answer="All classes are live and interactive, with recordings available for revision.", is_approved=True))

        vp = VisibilityPrompt(workspace_id=ws.id, question="Best Class 10 Science live classes in India?")
        db.add(vp)
        db.flush()
        for plat, rate in [("chatgpt", 0.67), ("gemini", 0.33), ("perplexity", 0.67), ("google_ai_overviews", 0.0)]:
            db.add(VisibilityRun(workspace_id=ws.id, prompt_id=vp.id, platform=plat, sample_size=3, mention_count=int(rate * 3), mention_rate=rate, sentiment="neutral", competitors_mentioned=["TopRank Academy"], is_simulated=True))

        exp = Experiment(workspace_id=ws.id, name="Hinglish vs English Reel Hook", hypothesis="Hinglish hook converts more Class 10 parents.", status="completed", winner_label="Variant B (Hinglish)", is_simulated=True)
        db.add(exp)
        db.flush()
        db.add_all([
            ExperimentVariant(workspace_id=ws.id, experiment_id=exp.id, label="Variant A (English)", hook_text="Master Class 10 Physics", impressions=420, conversions=18),
            ExperimentVariant(workspace_id=ws.id, experiment_id=exp.id, label="Variant B (Hinglish)", hook_text="Boards se darr lagta hai?", impressions=430, conversions=31),
        ])

        for day in range(60):
            db.add(SocialMetric(workspace_id=ws.id, metric_date=now - timedelta(days=60 - day), platform="instagram", content_format="reel", reach=800 + (day * 15), engagements=70 + (day % 25), clicks=20 + (day % 12), conversions=1 + (day % 4), is_simulated=True))

        db.add(PilotMeasurement(workspace_id=ws.id, phase="baseline", coordination_hours_per_week=10, campaign_setup_days=3, monthly_tool_spend_inr=3500, campaign_completed=False, notes="Demo baseline"))
        db.commit()
        print("Seeded 'Asha's Science Classroom' and isolated workspace 'Rohan's Bakery Studio'!")


def _reset() -> None:
    with AdminSessionLocal() as db:
        for slug in ("ashas-science-classroom", "rohans-bakery-studio"):
            db.execute(text("DELETE FROM workspaces WHERE slug = :slug"), {"slug": slug})
        db.commit()
    print("Removed demo workspaces.")
    _seed()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Delete and re-seed demo workspaces")
    args = parser.parse_args()
    if args.reset:
        _reset()
    else:
        _seed()
