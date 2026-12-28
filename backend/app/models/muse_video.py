"""Phase 3 Muse video models: Attention Wizard projects, Clone a Reel blueprints,
AI Video (fal.ai Wan/Kling) clips, and idempotent webhook event tracking.
"""
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class MuseVideoProject(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Approval-gated Attention Wizard & Clone-a-Reel project (5 stages)."""

    __tablename__ = "muse_video_projects"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    format_type: Mapped[str] = mapped_column(String(32), default="short", nullable=False)  # short | long
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    sub_brand_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    voice_profile_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    voice_profile_version: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Clone a Reel metadata (format & beat structure only — never footage or scripts)
    blueprint_source: Mapped[str | None] = mapped_column(String(64), nullable=True)  # clarity_blueprint | manual
    blueprint_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # Current stage: script | audio | scene | reel | distribution | completed
    current_stage: Mapped[str] = mapped_column(String(32), default="script", nullable=False)
    stage_status: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Stage 1: Script
    beats: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    caption: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hashtags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    # Stage 2: Audio
    audio_job_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    audio_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    audio_duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    word_timings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    audio_hold_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)

    # Stage 4: Reel Render
    render_job_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    render_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    render_status: Mapped[str] = mapped_column(String(32), default="idle", nullable=False)  # idle | queued | processing | completed | failed
    render_hold_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    render_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Stage 5: Distribution
    content_item_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    engine_mode: Mapped[str] = mapped_column(String(16), default="mock", nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MuseAiVideoClip(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Separate hosted prompt-to-clip workflow via fal.ai (Wan / Kling)."""

    __tablename__ = "muse_ai_video_clips"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), default="fal", nullable=False)
    model_key: Mapped[str] = mapped_column(String(32), default="wan", nullable=False)  # wan | kling
    model_endpoint: Mapped[str] = mapped_column(String(128), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)  # queued | processing | completed | failed
    provider_job_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    video_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    points_hold_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    points_cost: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MuseWebhookEvent(Base, UUIDPrimaryKeyMixin):
    """Idempotency ledger for signed inbound video/fal webhooks."""

    __tablename__ = "muse_webhook_events"

    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
