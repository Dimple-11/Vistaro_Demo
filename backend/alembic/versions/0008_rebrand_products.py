"""Rename product keys and agent labels in existing workspaces.

Revision ID: 0008_rebrand_products
Revises: 0007_usage_reconcile
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0008_rebrand_products"
down_revision: Union[str, None] = "0007_usage_reconcile"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("competitor_snapshots", "dream_idea", new_column_name="muse_idea")
    op.execute(
        """
        UPDATE agent_registry
        SET product_key = CASE product_key
            WHEN 'lens' THEN 'clarity'
            WHEN 'dream' THEN 'muse'
            WHEN 'engagement' THEN 'pulse'
            ELSE product_key
        END,
        agent_name = CASE agent_name
            WHEN 'Lens Brand Audit' THEN 'Clarity Brand Audit'
            WHEN 'Dream Content Agent' THEN 'Muse Content Agent'
            ELSE agent_name
        END
        WHERE product_key IN ('lens', 'dream', 'engagement')
           OR agent_name IN ('Lens Brand Audit', 'Dream Content Agent')
        """
    )
    for table in ("tasks", "agent_runs", "approvals", "policies"):
        op.execute(
            f"""
            UPDATE {table}
            SET agent_name = CASE agent_name
                WHEN 'Lens Brand Audit' THEN 'Clarity Brand Audit'
                WHEN 'Dream Content Agent' THEN 'Muse Content Agent'
                ELSE agent_name
            END
            WHERE agent_name IN ('Lens Brand Audit', 'Dream Content Agent')
            """
        )


def downgrade() -> None:
    op.alter_column("competitor_snapshots", "muse_idea", new_column_name="dream_idea")
    for table in ("tasks", "agent_runs", "approvals", "policies"):
        op.execute(
            f"""
            UPDATE {table}
            SET agent_name = CASE agent_name
                WHEN 'Clarity Brand Audit' THEN 'Lens Brand Audit'
                WHEN 'Muse Content Agent' THEN 'Dream Content Agent'
                ELSE agent_name
            END
            WHERE agent_name IN ('Clarity Brand Audit', 'Muse Content Agent')
            """
        )
    op.execute(
        """
        UPDATE agent_registry
        SET product_key = CASE product_key
            WHEN 'clarity' THEN 'lens'
            WHEN 'muse' THEN 'dream'
            WHEN 'pulse' THEN 'engagement'
            ELSE product_key
        END,
        agent_name = CASE agent_name
            WHEN 'Clarity Brand Audit' THEN 'Lens Brand Audit'
            WHEN 'Muse Content Agent' THEN 'Dream Content Agent'
            ELSE agent_name
        END
        WHERE product_key IN ('clarity', 'muse', 'pulse')
           OR agent_name IN ('Clarity Brand Audit', 'Muse Content Agent')
        """
    )
