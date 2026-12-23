"""add retailer adapter slug

Revision ID: i9f5a2d7c4b1
Revises: h8e4f1c3d6a2
Create Date: 2026-12-20 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "i9f5a2d7c4b1"
down_revision: str | Sequence[str] | None = "h8e4f1c3d6a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the nullable adapter association to retailers."""
    op.add_column(
        "retailers",
        sa.Column("adapter_slug", sa.String(length=50), nullable=True),
    )


def downgrade() -> None:
    """Remove only the adapter association."""
    op.drop_column("retailers", "adapter_slug")
