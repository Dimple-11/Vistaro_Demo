"""Add a safe lookup for published storefronts.

Revision ID: 0005_public_store_lookup
Revises: 0004_public_storefront
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005_public_store_lookup"
down_revision: Union[str, None] = "0004_public_storefront"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION lookup_published_store(store_slug text)
        RETURNS TABLE (workspace_id uuid, store_name varchar, store_slug varchar)
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT w.id, w.name, w.slug
            FROM public.workspaces AS w
            WHERE w.slug = store_slug AND w.store_published IS TRUE
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION lookup_published_store(text) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION lookup_published_store(text) TO vistaro_app")


def downgrade() -> None:
    op.execute("DROP FUNCTION lookup_published_store(text)")
