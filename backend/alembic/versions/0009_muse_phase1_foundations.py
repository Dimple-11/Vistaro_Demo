"""Muse Phase 1 Foundations: Points ledger, durable jobs, locks, outbox events, invites, encrypted social connections, append-only triggers.

Revision ID: 0009_muse_phase1_foundations
Revises: 0008_rebrand_products
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009_muse_phase1_foundations"
down_revision: Union[str, None] = "0008_rebrand_products"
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
    # 1. Extend workspaces with Muse timezone, Points balance/holds, and LLM monthly budget cap
    op.add_column(
        "workspaces",
        sa.Column("points_balance", sa.Integer(), nullable=False, server_default="50"),
    )
    op.add_column(
        "workspaces",
        sa.Column("points_held", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "workspaces",
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Kolkata"),
    )
    op.add_column(
        "workspaces",
        sa.Column("monthly_llm_budget_usd", sa.Numeric(10, 4), nullable=True),
    )
    op.create_check_constraint("ck_workspaces_points_balance_nonneg", "workspaces", "points_balance >= 0")
    op.create_check_constraint("ck_workspaces_points_held_nonneg", "workspaces", "points_held >= 0")
    op.create_check_constraint("ck_workspaces_points_held_le_balance", "workspaces", "points_held <= points_balance")

    # 2. Extend usage_records for per-feature metering & request tracing
    op.add_column(
        "usage_records",
        sa.Column("feature", sa.String(64), nullable=False, server_default="general"),
    )
    op.add_column(
        "usage_records",
        sa.Column("request_id", sa.String(64), nullable=True),
    )

    # 3. Extend content_items with failure reason, voice pinning, and cancellation timestamp
    op.add_column("content_items", sa.Column("failure_reason", sa.Text(), nullable=True))
    op.add_column("content_items", sa.Column("voice_profile_version", sa.Integer(), nullable=True))
    op.add_column("content_items", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))

    # 4. Append-only Muse Points ledger
    op.create_table(
        "muse_points_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("entry_type", sa.String(32), nullable=False),
        sa.Column("points_delta", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("held_delta", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("held_after", sa.Integer(), nullable=False),
        sa.Column("hold_id", postgresql.UUID(as_uuid=False), nullable=True),
        sa.Column("reference_type", sa.String(64), nullable=True),
        sa.Column("reference_id", sa.String(128), nullable=True),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=True),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_points_ledger_workspace_id", "muse_points_ledger", ["workspace_id"])
    op.create_index("ix_muse_points_ledger_hold_id", "muse_points_ledger", ["hold_id"])
    op.create_index("ix_muse_points_ledger_created_at", "muse_points_ledger", ["created_at"])

    # Backfill initial starter Points grant for existing workspaces
    op.execute(
        """
        INSERT INTO muse_points_ledger (
            id, workspace_id, entry_type, points_delta, held_delta,
            balance_after, held_after, reference_type, description, created_at
        )
        SELECT gen_random_uuid(), id, 'grant', points_balance, 0,
               points_balance, 0, 'signup', 'Initial starter Muse Points balance', now()
        FROM workspaces
        """
    )

    # 5. Token-based workspace invites
    op.create_table(
        "workspace_invites",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="viewer"),
        sa.Column("token_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("invited_by", postgresql.UUID(as_uuid=False), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_invites_workspace_id", "workspace_invites", ["workspace_id"])
    op.create_index("ix_workspace_invites_email", "workspace_invites", ["email"])
    op.create_index("ix_workspace_invites_token_hash", "workspace_invites", ["token_hash"])

    # 6. Durable background jobs + DLQ
    op.create_table(
        "muse_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("job_type", sa.String(64), nullable=False),
        sa.Column("queue_name", sa.String(64), nullable=False, server_default="default"),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dead_lettered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_muse_jobs_workspace_id", "muse_jobs", ["workspace_id"])
    op.create_index("ix_muse_jobs_job_type", "muse_jobs", ["job_type"])
    op.create_index("ix_muse_jobs_status", "muse_jobs", ["status"])
    op.create_index("ix_muse_jobs_next_retry_at", "muse_jobs", ["next_retry_at"])

    # 7. Distributed scheduler run locks
    op.create_table(
        "scheduler_locks",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("lock_name", sa.String(128), unique=True, nullable=False),
        sa.Column("owner_id", sa.String(128), nullable=False),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("acquired_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_scheduler_locks_lock_name", "scheduler_locks", ["lock_name"])
    op.create_index("ix_scheduler_locks_expires_at", "scheduler_locks", ["expires_at"])

    # 8. Transactional outbox for ecosystem events
    op.create_table(
        "domain_events",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(128), nullable=False),
        sa.Column("aggregate_type", sa.String(64), nullable=False),
        sa.Column("aggregate_id", sa.String(128), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_domain_events_workspace_id", "domain_events", ["workspace_id"])
    op.create_index("ix_domain_events_event_type", "domain_events", ["event_type"])
    op.create_index("ix_domain_events_status", "domain_events", ["status"])
    op.create_index("ix_domain_events_created_at", "domain_events", ["created_at"])

    # 9. Encrypted social OAuth connections
    op.create_table(
        "social_connections",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("platform", sa.String(32), nullable=False),
        sa.Column("account_type", sa.String(32), nullable=False, server_default="personal"),
        sa.Column("account_id", sa.String(128), nullable=False),
        sa.Column("account_name", sa.String(255), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("access_token_encrypted", sa.Text(), nullable=False),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=True),
        sa.Column("token_key_id", sa.String(32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="connected"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "platform", "account_id", name="uq_workspace_platform_account"),
    )
    op.create_index("ix_social_connections_workspace_id", "social_connections", ["workspace_id"])

    # 10. Enable strict FORCE RLS on all new tenant tables
    for tbl in (
        "muse_points_ledger",
        "workspace_invites",
        "muse_jobs",
        "domain_events",
        "social_connections",
    ):
        _enable_strict_rls(tbl)

    # 11. Grants to non-superuser vistaro_app
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON workspace_invites, muse_jobs, scheduler_locks, domain_events, social_connections TO vistaro_app"
    )
    op.execute("GRANT SELECT, INSERT ON muse_points_ledger TO vistaro_app")

    # 12. Enforce append-only triggers on ledger tables (matching audit_events)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_ledger_modification()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only: % is not permitted', TG_TABLE_NAME, TG_OP;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_muse_points_ledger_append_only
        BEFORE UPDATE OR DELETE ON muse_points_ledger
        FOR EACH ROW
        EXECUTE FUNCTION prevent_ledger_modification();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_credit_transactions_append_only
        BEFORE UPDATE OR DELETE ON credit_transactions
        FOR EACH ROW
        EXECUTE FUNCTION prevent_ledger_modification();
        """
    )
    op.execute("REVOKE UPDATE, DELETE ON credit_transactions FROM vistaro_app")
    op.execute("REVOKE UPDATE, DELETE ON muse_points_ledger FROM vistaro_app")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_credit_transactions_append_only ON credit_transactions")
    op.execute("DROP TRIGGER IF EXISTS trg_muse_points_ledger_append_only ON muse_points_ledger")
    op.execute("DROP FUNCTION IF EXISTS prevent_ledger_modification()")
    op.execute("GRANT UPDATE, DELETE ON credit_transactions TO vistaro_app")

    for tbl in (
        "social_connections",
        "domain_events",
        "scheduler_locks",
        "muse_jobs",
        "workspace_invites",
        "muse_points_ledger",
    ):
        op.drop_table(tbl)

    op.drop_column("content_items", "cancelled_at")
    op.drop_column("content_items", "voice_profile_version")
    op.drop_column("content_items", "failure_reason")

    op.drop_column("usage_records", "request_id")
    op.drop_column("usage_records", "feature")

    op.drop_constraint("ck_workspaces_points_held_le_balance", "workspaces", type_="check")
    op.drop_constraint("ck_workspaces_points_held_nonneg", "workspaces", type_="check")
    op.drop_constraint("ck_workspaces_points_balance_nonneg", "workspaces", type_="check")
    op.drop_column("workspaces", "monthly_llm_budget_usd")
    op.drop_column("workspaces", "timezone")
    op.drop_column("workspaces", "points_held")
    op.drop_column("workspaces", "points_balance")
