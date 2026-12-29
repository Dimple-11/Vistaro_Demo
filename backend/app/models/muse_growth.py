"""Phase 4 Muse Growth Channels models:
- Train Your AI Voice (founder audio memos -> Whisper transcript -> LinkedIn/X drafts + pillars)
- SEO Engine & Writer Agent (alternatives, cost guides, blog drafts + FAQ JSON-LD + WordPress)
- Hacker News & Reddit drafts (manual post only; never auto-submit)
- YouTube read-only video stats tracking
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

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class MuseVoiceMemo(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Founder audio memo transcribed with Whisper into drafts and content pillars.

    NOTE: This does NOT train a custom voice model; it only transcribes spoken ideas.
    """

    __tablename__ = "muse_voice_memos"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), default="memo.webm", nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    transcript: Mapped[str] = mapped_column(Text, default="", nullable=False)
    content_pillars: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    linkedin_draft: Mapped[str] = mapped_column(Text, default="", nullable=False)
    x_draft: Mapped[str] = mapped_column(Text, default="", nullable=False)
    points_hold_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MuseWordpressConnection(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-workspace encrypted WordPress REST credentials for Writer Agent."""

    __tablename__ = "muse_wordpress_connections"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    site_url: Mapped[str] = mapped_column(String(500), nullable=False)
    username: Mapped[str] = mapped_column(String(255), nullable=False)
    app_password_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    token_key_id: Mapped[str] = mapped_column(String(32), default="k1", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="connected", nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class MuseSeoArticle(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Long-form SEO Engine articles (alternatives, cost_guide) and Writer Agent blog drafts."""

    __tablename__ = "muse_seo_articles"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    article_type: Mapped[str] = mapped_column(String(32), nullable=False)  # alternatives | cost_guide | blog
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    slug: Mapped[str] = mapped_column(String(300), nullable=False)
    target_keyword: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    meta_description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    body_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    faq_items: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list, nullable=False)
    faq_json_ld: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    internal_links: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list, nullable=False)
    forbidden_violations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)  # draft | in_review | approved | published
    approval_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    wordpress_post_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    wordpress_status: Mapped[str | None] = mapped_column(String(32), nullable=True)  # draft | publish
    wordpress_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MuseGrowthDraft(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Manual-post-only drafts for Hacker News (Show HN / Ask HN) and Reddit replies."""

    __tablename__ = "muse_growth_drafts"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(32), nullable=False)  # hacker_news | reddit
    draft_type: Mapped[str] = mapped_column(String(32), default="show_hn", nullable=False)  # show_hn | ask_hn | reply
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    subreddit: Mapped[str | None] = mapped_column(String(128), nullable=True)
    relevance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    disclosure_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    manual_only: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MuseYoutubeVideo(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Read-only YouTube video tracking via YouTube Data API v3."""

    __tablename__ = "muse_youtube_videos"

    workspace_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    video_id: Mapped[str] = mapped_column(String(64), nullable=False)
    video_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    channel_title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    view_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    like_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    comment_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    metric_source: Mapped[str] = mapped_column(String(32), default="simulated", nullable=False)  # api | manual | simulated
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
