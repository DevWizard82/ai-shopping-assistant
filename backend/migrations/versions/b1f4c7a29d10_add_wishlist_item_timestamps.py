"""add wishlist item timestamps

Revision ID: b1f4c7a29d10
Revises: af73c2d9369c
Create Date: 2026-12-15 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b1f4c7a29d10"
down_revision: str | Sequence[str] | None = "af73c2d9369c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the timestamp columns the API and repository already expect."""
    op.add_column(
        "wishlist_items",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "wishlist_items",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove the wishlist timestamp columns."""
    op.drop_column("wishlist_items", "updated_at")
    op.drop_column("wishlist_items", "created_at")
