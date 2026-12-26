"""Unified adapter interfaces for email, messaging, publishing, and AI visibility."""
from __future__ import annotations

import hashlib
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any

from app.core.config import settings


@dataclass
class DispatchResult:
    channel: str
    recipient: str
    status: str  # sent | simulated_sent | failed
    is_simulated: bool
    provider_message_id: str
    detail: str = ""


class EmailAdapter:
    """Real SMTP email adapter (uses Mailpit locally)."""

    def send(self, recipient: str, subject: str, body: str) -> DispatchResult:
        msg_id = hashlib.sha1(f"{recipient}:{subject}:{body}".encode("utf-8")).hexdigest()[:12]
        if settings.DEMO_MODE and not settings.SMTP_USER and settings.SMTP_HOST in ("localhost", "mailpit"):
            # Try real local SMTP (Mailpit) first; fall back cleanly to simulated if unreachable
            try:
                self._send_smtp(recipient, subject, body)
                return DispatchResult(
                    channel="email",
                    recipient=recipient,
                    status="sent",
                    is_simulated=False,
                    provider_message_id=f"smtp-{msg_id}",
                    detail=f"Sent via SMTP ({settings.SMTP_HOST}:{settings.SMTP_PORT})",
                )
            except OSError:
                return DispatchResult(
                    channel="email",
                    recipient=recipient,
                    status="simulated_sent",
                    is_simulated=True,
                    provider_message_id=f"sim-email-{msg_id}",
                    detail="Local SMTP (Mailpit) not reachable; recorded as simulated send",
                )

        self._send_smtp(recipient, subject, body)
        return DispatchResult(
            channel="email",
            recipient=recipient,
            status="sent",
            is_simulated=False,
            provider_message_id=f"smtp-{msg_id}",
            detail=f"Sent via SMTP ({settings.SMTP_HOST}:{settings.SMTP_PORT})",
        )

    def _send_smtp(self, recipient: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = settings.SMTP_FROM
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=5) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            if settings.SMTP_USER and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(message)


class SimulatedWhatsAppAdapter:
    """Simulated WhatsApp adapter behind the same interface as EmailAdapter."""

    def send(self, recipient: str, subject: str, body: str) -> DispatchResult:
        msg_id = hashlib.sha1(f"wa:{recipient}:{body}".encode("utf-8")).hexdigest()[:12]
        return DispatchResult(
            channel="whatsapp",
            recipient=recipient,
            status="simulated_sent",
            is_simulated=True,
            provider_message_id=f"sim-wa-{msg_id}",
            detail="Simulated WhatsApp message (ready for WhatsApp Business Platform)",
        )


class SimulatedSocialPublisher:
    """Simulated social publishing adapter."""

    def publish(self, platform: str, title: str, body: str) -> dict[str, Any]:
        post_id = hashlib.sha1(f"{platform}:{title}:{body}".encode("utf-8")).hexdigest()[:10]
        return {
            "platform": platform,
            "external_post_id": f"sim-{platform}-{post_id}",
            "status": "published",
            "is_simulated": True,
        }


email_adapter = EmailAdapter()
whatsapp_adapter = SimulatedWhatsAppAdapter()
social_publisher = SimulatedSocialPublisher()
