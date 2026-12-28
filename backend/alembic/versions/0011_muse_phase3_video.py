"""Muse Phase 3 Video schema: Attention Wizard projects, AI Video clips, webhook idempotency ledger.

Revision ID: 0011_muse_phase3_video
Revises: 0010_muse_phase2_core
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011_muse_phase3_video"
down_revision: Union[str, None] = "0010_muse_phase2_core"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _enable_strict_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table}_workspace_isolation ON {table}
        USING (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid)
        WITH CHECK (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid)
        """
    )


def upgrade() -> None:
    op.create_table(
        "muse_video_projects",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=True),
        sa.Column("format_type", sa.String(32), nullable=False, server_default="short"),
        sa.Column("language", sa.String(32), nullable=False, server_default="en"),
        sa.Column("sub_brand_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("voice_profile_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("voice_profile_version", sa.Integer(), nullable=True),
        sa.Column("blueprint_source", sa.String(64), nullable=True),
        sa.Column("blueprint_id", sa.String(128), nullable=True),
        sa.Column("current_stage", sa.String(32), nullable=False, server_default="script"),
        sa.Column("stage_status", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("beats", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("caption", sa.Text(), nullable=False, server_default=""),
        sa.Column("hashtags", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("audio_job_id", sa.String(128), nullable=True),
        sa.Column("audio_url", sa.String(1500), nullable=True),
        sa.Column("audio_duration_seconds", sa.Float(), nullable=True),
        sa.Column("word_timings", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("audio_hold_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("render_job_id", sa.String(128), nullable=True),
        sa.Column("render_url", sa.String(1500), nullable=True),
        sa.Column("render_status", sa.String(32), nullable=False, server_default="idle"),
        sa.Column("render_hold_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("render_error", sa.Text(), nullable=True),
        sa.Column("content_item_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("engine_mode", sa.String(16), nullable=False, server_default="mock"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_video_projects_workspace_id", "muse_video_projects", ["workspace_id"])

    op.create_table(
        "muse_ai_video_clips",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False, server_default="fal"),
        sa.Column("model_key", sa.String(32), nullable=False, server_default="wan"),
        sa.Column("model_endpoint", sa.String(128), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("provider_job_id", sa.String(128), nullable=True),
        sa.Column("video_url", sa.String(1500), nullable=True),
        sa.Column("points_hold_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("points_cost", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_ai_video_clips_workspace_id", "muse_ai_video_clips", ["workspace_id"])
    op.create_index("ix_muse_ai_video_clips_provider_job_id", "muse_ai_video_clips", ["provider_job_id"])

    op.create_table(
        "muse_webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("event_id", sa.String(128), unique=True, nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_webhook_events_event_id", "muse_webhook_events", ["event_id"])

    _enable_strict_rls("muse_video_projects")
    _enable_strict_rls("muse_ai_video_clips")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON muse_video_projects, muse_ai_video_clips, muse_webhook_events TO vistaro_app")


def downgrade() -> None:
    op.drop_table("muse_webhook_events")
    op.drop_table("muse_ai_video_clips")
    op.drop_table("muse_video_projects")
