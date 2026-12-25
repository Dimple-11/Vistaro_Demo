"""Add publication state for workspace storefronts.

Revision ID: 0004_public_storefront
Revises: 0003_phase5_p1
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_public_storefront"
down_revision: Union[str, None] = "0003_phase5_p1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "workspaces",
        sa.Column("store_published", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("workspaces", "store_published")
