"""add user role column

Revision ID: c2d5e8f10a3b
Revises: b1f4c7a29d10
Create Date: 2026-12-19 21:25:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c2d5e8f10a3b"
down_revision: str | Sequence[str] | None = "b1f4c7a29d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add role column to users table defaulting to 'user'."""
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=20),
            server_default="user",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove role column from users table."""
    op.drop_column("users", "role")
