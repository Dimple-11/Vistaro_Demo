"""Muse Phase 4 Growth Channels schema: voice memos, SEO articles, WordPress, HN/Reddit drafts, YouTube tracking.

Revision ID: 0012_muse_phase4_growth
Revises: 0011_muse_phase3_video
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012_muse_phase4_growth"
down_revision: Union[str, None] = "0011_muse_phase3_video"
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
        "muse_voice_memos",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False, server_default="memo.webm"),
        sa.Column("language", sa.String(32), nullable=False, server_default="en"),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=False, server_default=""),
        sa.Column("content_pillars", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("linkedin_draft", sa.Text(), nullable=False, server_default=""),
        sa.Column("x_draft", sa.Text(), nullable=False, server_default=""),
        sa.Column("points_hold_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_voice_memos_workspace_id", "muse_voice_memos", ["workspace_id"])

    op.create_table(
        "muse_wordpress_connections",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("site_url", sa.String(500), nullable=False),
        sa.Column("username", sa.String(255), nullable=False),
        sa.Column("app_password_encrypted", sa.Text(), nullable=False),
        sa.Column("token_key_id", sa.String(32), nullable=False, server_default="k1"),
        sa.Column("status", sa.String(32), nullable=False, server_default="connected"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_wordpress_connections_workspace_id", "muse_wordpress_connections", ["workspace_id"])

    op.create_table(
        "muse_seo_articles",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("article_type", sa.String(32), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("slug", sa.String(300), nullable=False),
        sa.Column("target_keyword", sa.String(255), nullable=False, server_default=""),
        sa.Column("meta_description", sa.String(500), nullable=False, server_default=""),
        sa.Column("body_markdown", sa.Text(), nullable=False, server_default=""),
        sa.Column("faq_items", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("faq_json_ld", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("internal_links", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("forbidden_violations", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("approval_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("wordpress_post_id", sa.String(128), nullable=True),
        sa.Column("wordpress_status", sa.String(32), nullable=True),
        sa.Column("wordpress_url", sa.String(1000), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_seo_articles_workspace_id", "muse_seo_articles", ["workspace_id"])

    op.create_table(
        "muse_growth_drafts",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("channel", sa.String(32), nullable=False),
        sa.Column("draft_type", sa.String(32), nullable=False, server_default="show_hn"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_url", sa.String(1000), nullable=True),
        sa.Column("subreddit", sa.String(128), nullable=True),
        sa.Column("relevance_score", sa.Float(), nullable=True),
        sa.Column("disclosure_included", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("manual_only", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_growth_drafts_workspace_id", "muse_growth_drafts", ["workspace_id"])

    op.create_table(
        "muse_youtube_videos",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("video_id", sa.String(64), nullable=False),
        sa.Column("video_url", sa.String(1000), nullable=False),
        sa.Column("title", sa.String(300), nullable=False, server_default=""),
        sa.Column("channel_title", sa.String(255), nullable=False, server_default=""),
        sa.Column("view_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("like_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("comment_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metric_source", sa.String(32), nullable=False, server_default="simulated"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_youtube_videos_workspace_id", "muse_youtube_videos", ["workspace_id"])

    tables = (
        "muse_voice_memos",
        "muse_wordpress_connections",
        "muse_seo_articles",
        "muse_growth_drafts",
        "muse_youtube_videos",
    )
    for t in tables:
        _enable_strict_rls(t)
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {', '.join(tables)} TO vistaro_app")


def downgrade() -> None:
    op.drop_table("muse_youtube_videos")
    op.drop_table("muse_growth_drafts")
    op.drop_table("muse_seo_articles")
    op.drop_table("muse_wordpress_connections")
    op.drop_table("muse_voice_memos")
