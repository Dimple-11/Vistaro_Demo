"""Phase 2 Muse core models: sub-brands, per-language voice profiles, onboarding runs,
CMO chat, Autopilot, media assets, content comments, and OAuth state storage.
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
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class MuseSubBrand(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "muse_sub_brands"
    __table_args__ = (UniqueConstraint("workspace_id", "slug", name="uq_muse_sub_brand_ws_slug"),)

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    colors: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    assets: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    social_handles: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    custom_fields: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)


class MuseVoiceProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "muse_voice_profiles"
    __table_args__ = (
        UniqueConstraint("workspace_id", "sub_brand_id", "language", "version", name="uq_muse_voice_version"),
    )

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sub_brand_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("muse_sub_brands.id", ondelete="CASCADE"), nullable=False, index=True
    )
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    tone: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    persona: Mapped[str] = mapped_column(Text, default="", nullable=False)
    target_audience: Mapped[str] = mapped_column(Text, default="", nullable=False)
    vocabulary: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferred_phrases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    forbidden_phrases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    guidelines: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sample_posts: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)  # manual | onboarding | clarity


class MuseOnboardingRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "muse_onboarding_runs"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    website_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    pages_fetched: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)  # draft | saved | failed
    profile: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    voice_guide: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    inferred_competitors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    channel_strategy_30d: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    seo_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    saved_sub_brand_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MuseCmoMessage(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "muse_cmo_messages"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    context_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class MuseAutopilotConfig(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "muse_autopilot_configs"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    sub_brand_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("muse_sub_brands.id", ondelete="SET NULL"), nullable=True
    )
    voice_profile_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("muse_voice_profiles.id", ondelete="SET NULL"), nullable=True
    )
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="linkedin", nullable=False)
    theme: Mapped[str] = mapped_column(Text, nullable=False)
    daily_post_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_run_date: Mapped[str | None] = mapped_column(String(16), nullable=True)  # YYYY-MM-DD in workspace TZ
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class MuseAutopilotRun(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "muse_autopilot_runs"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    config_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("muse_autopilot_configs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_date: Mapped[str] = mapped_column(String(16), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)  # running | completed | failed
    drafts_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MuseMediaAsset(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "muse_media_assets"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_item_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=False), ForeignKey("content_items.id", ondelete="SET NULL"), nullable=True, index=True
    )
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False)  # stock_image | ai_image
    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # pexels | pixabay | openverse | fal
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    url: Mapped[str] = mapped_column(String(1500), nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1500), nullable=True)
    license_name: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    attribution_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    attribution_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    points_hold_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    points_cost: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ready", nullable=False)  # ready | pending | failed
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class MuseContentComment(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "muse_content_comments"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_item_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    author_name: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class OAuthState(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "oauth_states"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    account_type: Mapped[str] = mapped_column(String(32), default="personal", nullable=False)
    state_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    code_verifier_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    redirect_uri: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
