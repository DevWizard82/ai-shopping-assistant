"""add ingestion attempt normalization completion

Revision ID: h8e4f1c3d6a2
Revises: g7d3e0b2c5f9
Create Date: 2026-12-20 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "h8e4f1c3d6a2"
down_revision: str | Sequence[str] | None = "g7d3e0b2c5f9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Track whether normalization completed; existing attempts are false."""
    op.add_column(
        "ingestion_attempts",
        sa.Column(
            "normalization_completed",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove the normalization-completion flag."""
    op.drop_column("ingestion_attempts", "normalization_completed")
