"""Lead Master — explained 0-100 lead scoring and personalized follow-up drafting."""
from __future__ import annotations


def score_lead(
    *,
    email: str | None,
    phone: str | None,
    consent_given: bool,
    source: str,
    notes: str = "",
    has_campaign: bool = False,
) -> tuple[int, list[str]]:
    score = 20
    reasons: list[str] = ["Base score for captured enquiry (+20)."]

    if email:
        score += 20
        reasons.append("Verified email address provided (+20).")
    if phone:
        score += 15
        reasons.append("Phone / WhatsApp number provided (+15).")
    if consent_given:
        score += 20
        reasons.append("Explicit communication consent given (+20).")
    if has_campaign or source not in ("", "manual"):
        score += 10
        reasons.append(f"Attributed to active source/campaign '{source}' (+10).")
    if any(k in notes.lower() for k in ("batch", "course", "price", "fee", "join", "enroll", "demo", "class")):
        score += 15
        reasons.append("High-intent keywords found in enquiry notes (+15).")

    score = max(0, min(100, score))
    return score, reasons


def draft_followup_sequence(lead_name: str, source: str, channel: str = "email") -> list[dict[str, str]]:
    first_name = lead_name.split()[0] if lead_name.strip() else "there"
    return [
        {
            "step": "1",
            "channel": channel,
            "subject": f"Hi {first_name}, thanks for your enquiry!",
            "body": (
                f"Hi {first_name},\n\n"
                f"Thanks for reaching out via {source}. I'd love to share the batch schedule and answer any questions. "
                f"Would you like to book a quick 15-minute demo call?\n\n"
                f"Reply STOP anytime to opt out."
            ),
        },
        {
            "step": "2",
            "channel": channel,
            "subject": f"Quick follow-up for {first_name}",
            "body": (
                f"Hi {first_name},\n\n"
                f"Just checking in — we still have a few seats open for the upcoming live session. "
                f"Let me know if you want the syllabus PDF or a free trial link.\n\n"
                f"Reply STOP anytime to opt out."
            ),
        },
    ]
