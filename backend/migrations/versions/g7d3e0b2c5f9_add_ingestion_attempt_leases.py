"""add ingestion attempt leases and saga stage

Revision ID: g7d3e0b2c5f9
Revises: f6c2d9a1b4e8
Create Date: 2026-12-20 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "g7d3e0b2c5f9"
down_revision: str | Sequence[str] | None = "f6c2d9a1b4e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add ownership, lease and stage fields to ingestion attempts."""
    op.add_column(
        "ingestion_attempts",
        sa.Column("worker_token", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "ingestion_attempts",
        sa.Column(
            "lease_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "ingestion_attempts",
        sa.Column(
            "claim_generation",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "ingestion_attempts",
        sa.Column(
            "stage",
            sa.String(length=20),
            server_default="association",
            nullable=False,
        ),
    )

    op.drop_constraint(
        "ck_ingestion_attempt_status",
        "ingestion_attempts",
        type_="check",
    )
    op.create_check_constraint(
        "ck_ingestion_attempt_status",
        "ingestion_attempts",
        "status IN ('pending', 'processing', 'succeeded', 'failed')",
    )
    op.create_check_constraint(
        "ck_ingestion_attempt_stage",
        "ingestion_attempts",
        "stage IN ('association', 'normalization', 'finalization', 'done')",
    )
    op.create_index(
        "ix_ingestion_attempt_claim",
        "ingestion_attempts",
        ["status", "lease_expires_at"],
    )


def downgrade() -> None:
    """Remove lease fields.

    Rows in ``processing`` cannot satisfy the older status check, so they are
    returned to ``pending`` before the constraint is restored.
    """
    op.execute(
        "UPDATE ingestion_attempts SET status = 'pending' WHERE status = 'processing'"
    )

    op.drop_index("ix_ingestion_attempt_claim", table_name="ingestion_attempts")
    op.drop_constraint(
        "ck_ingestion_attempt_stage",
        "ingestion_attempts",
        type_="check",
    )
    op.drop_constraint(
        "ck_ingestion_attempt_status",
        "ingestion_attempts",
        type_="check",
    )
    op.create_check_constraint(
        "ck_ingestion_attempt_status",
        "ingestion_attempts",
        "status IN ('pending', 'succeeded', 'failed')",
    )

    op.drop_column("ingestion_attempts", "stage")
    op.drop_column("ingestion_attempts", "claim_generation")
    op.drop_column("ingestion_attempts", "lease_expires_at")
    op.drop_column("ingestion_attempts", "worker_token")
