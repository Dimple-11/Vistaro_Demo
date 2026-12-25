"""Reconcile AI usage recorded before demo credits were introduced.

Revision ID: 0007_usage_reconcile
Revises: 0006_workspace_credits
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0007_usage_reconcile"
down_revision: Union[str, None] = "0006_workspace_credits"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        WITH usage_totals AS (
            SELECT workspace_id, SUM(total_tokens)::integer AS tokens
            FROM usage_records
            GROUP BY workspace_id
        ),
        charges AS (
            SELECT
                w.id AS workspace_id,
                LEAST(w.token_balance, GREATEST(COALESCE(u.tokens, 0), 0)) AS charged
            FROM workspaces AS w
            LEFT JOIN usage_totals AS u ON u.workspace_id = w.id
        )
        INSERT INTO credit_transactions (
            id, workspace_id, transaction_type, token_delta, balance_after,
            package_code, description, created_at
        )
        SELECT
            gen_random_uuid(),
            c.workspace_id,
            'usage',
            -c.charged,
            w.token_balance - c.charged,
            NULL,
            'Previously recorded AI usage',
            now()
        FROM charges AS c
        JOIN workspaces AS w ON w.id = c.workspace_id
        WHERE c.charged > 0
        """
    )
    op.execute(
        """
        WITH usage_totals AS (
            SELECT workspace_id, SUM(total_tokens)::integer AS tokens
            FROM usage_records
            GROUP BY workspace_id
        )
        UPDATE workspaces AS w
        SET token_balance = GREATEST(0, w.token_balance - GREATEST(COALESCE(u.tokens, 0), 0))
        FROM usage_totals AS u
        WHERE u.workspace_id = w.id
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM credit_transactions
        WHERE description = 'Previously recorded AI usage'
        """
    )
