"""add landed cost estimates

Revision ID: j1a2b3c4d5e6
Revises: i9f5a2d7c4b1
Create Date: 2026-12-21 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "j1a2b3c4d5e6"
down_revision: str | Sequence[str] | None = "i9f5a2d7c4b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Persist immutable landed-cost estimate snapshots."""
    op.create_table(
        "landed_cost_estimates",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("listing_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("display_currency", sa.String(length=3), nullable=False),
        sa.Column("item_price_amount", sa.Numeric(), nullable=False),
        sa.Column("item_price_currency", sa.String(length=3), nullable=False),
        sa.Column("known_subtotal_amount", sa.Numeric(), nullable=True),
        sa.Column("estimated_subtotal_amount", sa.Numeric(), nullable=True),
        sa.Column("exact_total_amount", sa.Numeric(), nullable=True),
        sa.Column("total_amount", sa.Numeric(), nullable=True),
        sa.Column("calculator_version", sa.String(length=20), nullable=False),
        sa.Column("rounding_scale", sa.Integer(), nullable=False),
        sa.Column("rounding_mode", sa.String(length=30), nullable=False),
        sa.Column("input_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("calculation_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('complete', 'partial', 'unavailable')",
            name="ck_landed_cost_estimates_status",
        ),
        sa.ForeignKeyConstraint(["listing_id"], ["product_listings.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_landed_cost_estimates_listing_id"),
        "landed_cost_estimates",
        ["listing_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_landed_cost_estimates_user_id"),
        "landed_cost_estimates",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_landed_cost_estimates_user_created",
        "landed_cost_estimates",
        ["user_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop landed-cost estimates only."""
    op.drop_index("ix_landed_cost_estimates_user_created", table_name="landed_cost_estimates")
    op.drop_index(op.f("ix_landed_cost_estimates_user_id"), table_name="landed_cost_estimates")
    op.drop_index(op.f("ix_landed_cost_estimates_listing_id"), table_name="landed_cost_estimates")
    op.drop_table("landed_cost_estimates")
