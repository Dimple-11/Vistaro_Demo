"""Muse Phase 2 Core Content & Publishing schema.

Revision ID: 0010_muse_phase2_core
Revises: 0009_muse_phase1_foundations
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010_muse_phase2_core"
down_revision: Union[str, None] = "0009_muse_phase1_foundations"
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
    # 1. Sub-brands & per-language versioned voice profiles
    op.create_table(
        "muse_sub_brands",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("colors", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("assets", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("social_handles", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("custom_fields", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "slug", name="uq_muse_sub_brand_ws_slug"),
    )
    op.create_index("ix_muse_sub_brands_workspace_id", "muse_sub_brands", ["workspace_id"])

    op.create_table(
        "muse_voice_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sub_brand_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("muse_sub_brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(32), nullable=False, server_default="en"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("tone", sa.String(255), nullable=False, server_default=""),
        sa.Column("persona", sa.Text(), nullable=False, server_default=""),
        sa.Column("target_audience", sa.Text(), nullable=False, server_default=""),
        sa.Column("vocabulary", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("preferred_phrases", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("forbidden_phrases", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("guidelines", sa.Text(), nullable=False, server_default=""),
        sa.Column("sample_posts", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("source", sa.String(32), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "sub_brand_id", "language", "version", name="uq_muse_voice_version"),
    )
    op.create_index("ix_muse_voice_profiles_workspace_id", "muse_voice_profiles", ["workspace_id"])
    op.create_index("ix_muse_voice_profiles_sub_brand_id", "muse_voice_profiles", ["sub_brand_id"])

    # 2. Onboarding runs & AI CMO chat
    op.create_table(
        "muse_onboarding_runs",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("website_url", sa.String(1000), nullable=False),
        sa.Column("pages_fetched", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("profile", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("voice_guide", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("inferred_competitors", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("channel_strategy_30d", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("seo_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("saved_sub_brand_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_onboarding_runs_workspace_id", "muse_onboarding_runs", ["workspace_id"])

    op.create_table(
        "muse_cmo_messages",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("context_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_cmo_messages_workspace_id", "muse_cmo_messages", ["workspace_id"])
    op.create_index("ix_muse_cmo_messages_created_at", "muse_cmo_messages", ["created_at"])

    # 3. Autopilot configs & run ledger
    op.create_table(
        "muse_autopilot_configs",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("sub_brand_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("muse_sub_brands.id", ondelete="SET NULL"), nullable=True),
        sa.Column("voice_profile_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("muse_voice_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("language", sa.String(32), nullable=False, server_default="en"),
        sa.Column("channel", sa.String(32), nullable=False, server_default="linkedin"),
        sa.Column("theme", sa.Text(), nullable=False),
        sa.Column("daily_post_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("last_run_date", sa.String(16), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_autopilot_configs_workspace_id", "muse_autopilot_configs", ["workspace_id"])

    op.create_table(
        "muse_autopilot_runs",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("config_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("muse_autopilot_configs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_date", sa.String(16), nullable=False),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="running"),
        sa.Column("drafts_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_autopilot_runs_workspace_id", "muse_autopilot_runs", ["workspace_id"])
    op.create_index("ix_muse_autopilot_runs_config_id", "muse_autopilot_runs", ["config_id"])

    # 4. Media assets (stock + AI images)
    op.create_table(
        "muse_media_assets",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("content_item_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("content_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("asset_type", sa.String(32), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(128), nullable=True),
        sa.Column("prompt", sa.Text(), nullable=False, server_default=""),
        sa.Column("url", sa.String(1500), nullable=False),
        sa.Column("thumbnail_url", sa.String(1500), nullable=True),
        sa.Column("license_name", sa.String(128), nullable=False, server_default=""),
        sa.Column("attribution_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("attribution_url", sa.String(1000), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("points_hold_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("points_cost", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(32), nullable=False, server_default="ready"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_media_assets_workspace_id", "muse_media_assets", ["workspace_id"])
    op.create_index("ix_muse_media_assets_content_item_id", "muse_media_assets", ["content_item_id"])
    op.create_index("ix_muse_media_assets_created_at", "muse_media_assets", ["created_at"])

    # 5. Content Board comments
    op.create_table(
        "muse_content_comments",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("content_item_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("author_name", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_content_comments_workspace_id", "muse_content_comments", ["workspace_id"])
    op.create_index("ix_muse_content_comments_content_item_id", "muse_content_comments", ["content_item_id"])

    # 6. OAuth states (CSRF + PKCE)
    op.create_table(
        "oauth_states",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("account_type", sa.String(32), nullable=False, server_default="personal"),
        sa.Column("state_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("code_verifier_encrypted", sa.Text(), nullable=True),
        sa.Column("redirect_uri", sa.String(500), nullable=False, server_default=""),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_oauth_states_workspace_id", "oauth_states", ["workspace_id"])
    op.create_index("ix_oauth_states_state_hash", "oauth_states", ["state_hash"])

    # 7. Extend campaigns
    op.add_column("campaigns", sa.Column("description", sa.Text(), nullable=False, server_default=""))
    op.add_column("campaigns", sa.Column("sub_brand_id", postgresql.UUID(as_uuid=False), nullable=True))
    op.add_column("campaigns", sa.Column("voice_profile_id", postgresql.UUID(as_uuid=False), nullable=True))
    op.add_column("campaigns", sa.Column("language", sa.String(32), nullable=False, server_default="en"))
    op.add_column("campaigns", sa.Column("post_count", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("campaigns", sa.Column("grounding_text", sa.Text(), nullable=False, server_default=""))
    op.add_column("campaigns", sa.Column("grounding_urls", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))

    # 8. Extend content_items
    op.add_column("content_items", sa.Column("sub_brand_id", postgresql.UUID(as_uuid=False), nullable=True))
    op.add_column("content_items", sa.Column("voice_profile_id", postgresql.UUID(as_uuid=False), nullable=True))
    op.add_column("content_items", sa.Column("category", sa.String(64), nullable=False, server_default="general"))
    op.add_column("content_items", sa.Column("notes", sa.Text(), nullable=False, server_default=""))
    op.add_column("content_items", sa.Column("reference_url", sa.String(1000), nullable=True))
    op.add_column("content_items", sa.Column("similarity_score", sa.Float(), nullable=True))
    op.add_column("content_items", sa.Column("grounding_source", sa.String(1000), nullable=True))
    op.add_column("content_items", sa.Column("autopilot_config_id", postgresql.UUID(as_uuid=False), nullable=True))
    op.add_column("content_items", sa.Column("social_connection_id", postgresql.UUID(as_uuid=False), nullable=True))
    op.add_column("content_items", sa.Column("external_post_id", sa.String(255), nullable=True))
    op.add_column("content_items", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("content_items", sa.Column("forbidden_violations", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))
    op.add_column("content_items", sa.Column("media_asset_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")))

    new_tables = (
        "muse_sub_brands",
        "muse_voice_profiles",
        "muse_onboarding_runs",
        "muse_cmo_messages",
        "muse_autopilot_configs",
        "muse_autopilot_runs",
        "muse_media_assets",
        "muse_content_comments",
        "oauth_states",
    )
    for tbl in new_tables:
        _enable_strict_rls(tbl)
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {', '.join(new_tables)} TO vistaro_app")


def downgrade() -> None:
    for col in (
        "media_asset_ids",
        "forbidden_violations",
        "published_at",
        "external_post_id",
        "social_connection_id",
        "autopilot_config_id",
        "grounding_source",
        "similarity_score",
        "reference_url",
        "notes",
        "category",
        "voice_profile_id",
        "sub_brand_id",
    ):
        op.drop_column("content_items", col)

    for col in (
        "grounding_urls",
        "grounding_text",
        "post_count",
        "language",
        "voice_profile_id",
        "sub_brand_id",
        "description",
    ):
        op.drop_column("campaigns", col)

    for tbl in (
        "oauth_states",
        "muse_content_comments",
        "muse_media_assets",
        "muse_autopilot_runs",
        "muse_autopilot_configs",
        "muse_cmo_messages",
        "muse_onboarding_runs",
        "muse_voice_profiles",
        "muse_sub_brands",
    ):
        op.drop_table(tbl)
