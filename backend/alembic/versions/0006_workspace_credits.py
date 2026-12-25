"""Add demo token packages and workspace credit ledger.

Revision ID: 0006_workspace_credits
Revises: 0005_public_store_lookup
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_workspace_credits"
down_revision: Union[str, None] = "0005_public_store_lookup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "workspaces",
        sa.Column("credit_plan", sa.String(32), nullable=False, server_default="free"),
    )
    op.add_column(
        "workspaces",
        sa.Column("token_balance", sa.Integer(), nullable=False, server_default="25000"),
    )
    op.create_table(
        "credit_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=False),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("transaction_type", sa.String(32), nullable=False),
        sa.Column("token_delta", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("package_code", sa.String(32), nullable=True),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_credit_transactions_workspace_id",
        "credit_transactions",
        ["workspace_id"],
    )
    op.create_index(
        "ix_credit_transactions_created_at",
        "credit_transactions",
        ["created_at"],
    )
    op.execute(
        """
        INSERT INTO credit_transactions (
            id, workspace_id, transaction_type, token_delta, balance_after,
            package_code, description, created_at
        )
        SELECT gen_random_uuid(), id, 'grant', token_balance, token_balance,
               'free', 'Initial demo token balance', now()
        FROM workspaces
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON credit_transactions TO vistaro_app")
    op.execute("ALTER TABLE credit_transactions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE credit_transactions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY credit_transactions_workspace_isolation ON credit_transactions
        USING (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid)
        WITH CHECK (workspace_id = NULLIF(current_setting('app.current_workspace_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    op.drop_table("credit_transactions")
    op.drop_column("workspaces", "token_balance")
    op.drop_column("workspaces", "credit_plan")
