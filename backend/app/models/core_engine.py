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


class BrandProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "brand_profiles"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_by: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=True)
    mission: Mapped[str] = mapped_column(Text, default="", nullable=False)
    audience: Mapped[str] = mapped_column(Text, default="", nullable=False)
    voice: Mapped[str] = mapped_column(Text, default="", nullable=False)
    words_to_use: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    words_to_avoid: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    colors: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    fonts: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)


class BrandAudit(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "brand_audits"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # text | url | image
    source_input: Mapped[str] = mapped_column(Text, nullable=False)
    messaging_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    voice_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    visual_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    overall_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    fixes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AgentRegistry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "agent_registry"
    __table_args__ = (UniqueConstraint("workspace_id", "agent_name", name="uq_workspace_agent"),)

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(128), nullable=False)
    product_key: Mapped[str] = mapped_column(String(64), nullable=False)
    motive: Mapped[str] = mapped_column(Text, default="", nullable=False)
    allowed_tools: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Goal(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "goals"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    target_metric: Mapped[str] = mapped_column(String(64), default="qualified_leads", nullable=False)
    target_value: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    current_value: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="planned", nullable=False)  # planned | active | completed | paused
    plan_accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=True)
    plan_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Task(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "tasks"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    goal_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(128), nullable=False)
    input_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    expected_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), default="low", nullable=False)  # low | medium | high
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)  # pending | running | waiting_approval | completed | failed | cancelled
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)


class TaskDependency(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "task_dependencies"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)
    depends_on_task_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False)


class AgentRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "agent_runs"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(128), nullable=False)
    task_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)
    input_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    output_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Campaign(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "campaigns"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    goal_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("goals.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    channel: Mapped[str] = mapped_column(String(64), default="multi", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    tracking_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sub_brand_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    voice_profile_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)
    post_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    grounding_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    grounding_urls: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)


class ContentItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "content_items"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), default="post", nullable=False)  # post | caption | video_script | lesson_script | email | campaign_plan
    language: Mapped[str] = mapped_column(String(32), default="en", nullable=False)  # en | hi | hinglish
    platform: Mapped[str] = mapped_column(String(64), default="instagram", nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    variants: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)  # draft | in_review | approved | scheduled | published | failed
    approval_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("approvals.id", ondelete="SET NULL"), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    brand_check_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tracking_link: Mapped[str | None] = mapped_column(String(255), nullable=True)
    brief_source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    voice_profile_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sub_brand_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    voice_profile_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    category: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reference_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    similarity_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    grounding_source: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    autopilot_config_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    social_connection_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), nullable=True)
    external_post_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    forbidden_violations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    media_asset_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CalendarEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "calendar_entries"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    content_item_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False)
    scheduled_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    channel: Mapped[str] = mapped_column(String(64), default="instagram", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="scheduled", nullable=False)


class Lead(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "leads"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True)
    content_item_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("content_items.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(128), default="manual", nullable=False)
    tracking_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stage: Mapped[str] = mapped_column(String(32), default="new", nullable=False)  # new | contacted | qualified | booked | won | lost
    score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_explanation: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class LeadActivity(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "lead_activities"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class FollowUp(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "follow_ups"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(32), default="email", nullable=False)  # email | whatsapp
    sequence_step: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    subject: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending_approval", nullable=False)  # pending_approval | approved | sent | stopped | failed
    approval_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("approvals.id", ondelete="SET NULL"), nullable=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Booking(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "bookings"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    slot_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    slot_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="confirmed", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class VisibilityPrompt(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "visibility_prompts"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="discovery", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class VisibilityRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "visibility_runs"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    prompt_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("visibility_prompts.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(64), nullable=False)  # chatgpt | gemini | perplexity | google_ai_overviews
    sample_size: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    mention_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mention_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    avg_position: Mapped[float | None] = mapped_column(Float, nullable=True)
    sentiment: Mapped[str] = mapped_column(String(32), default="neutral", nullable=False)
    cited_sources: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    competitors_mentioned: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class BrandMention(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "brand_mentions"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("visibility_runs.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(64), nullable=False)
    mentioned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    position: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sentiment: Mapped[str] = mapped_column(String(32), default="neutral", nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PilotMeasurement(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "pilot_measurements"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    phase: Mapped[str] = mapped_column(String(32), default="baseline", nullable=False)  # baseline | followup
    coordination_hours_per_week: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    campaign_setup_days: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    monthly_tool_spend_inr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    campaign_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class FeedbackEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "feedback_entries"

    workspace_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    entry_type: Mapped[str] = mapped_column(String(32), default="feedback", nullable=False)  # feedback | interview
    rating: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    submitted_by: Mapped[str | None] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=True)
