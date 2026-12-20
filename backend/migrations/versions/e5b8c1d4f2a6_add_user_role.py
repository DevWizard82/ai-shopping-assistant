"""add user role

Revision ID: e5b8c1d4f2a6
Revises: d4a7b2c9e1f3
Create Date: 2026-12-20 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5b8c1d4f2a6"
down_revision: str | Sequence[str] | None = "d4a7b2c9e1f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the role column; existing rows receive 'user'."""
    op.add_column(
        "users",
        sa.Column(
            "role",
            sa.String(length=20),
            server_default="user",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('user', 'curator', 'admin')",
    )


def downgrade() -> None:
    """Remove the role column."""
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_column("users", "role")
