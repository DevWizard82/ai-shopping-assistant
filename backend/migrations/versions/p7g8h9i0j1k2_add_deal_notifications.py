"""add in-app deal notifications

Revision ID: p7g8h9i0j1k2
Revises: o6f7a8b9c0d1
Create Date: 2026-12-26 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p7g8h9i0j1k2"
down_revision: str | Sequence[str] | None = "o6f7a8b9c0d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "deal_notifications",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("listing_id", sa.Uuid(), nullable=True),
        sa.Column("price_history_id", sa.Uuid(), nullable=False),
        sa.Column("product_name", sa.String(length=300), nullable=False),
        sa.Column("listing_title", sa.String(length=500), nullable=False),
        sa.Column("retailer_name", sa.String(length=150), nullable=True),
        sa.Column("listing_url", sa.String(length=1000), nullable=False),
        sa.Column(
            "previous_price",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
        ),
        sa.Column(
            "current_price",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "is_read",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["listing_id"], ["product_listings.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["price_history_id"], ["price_history.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "price_history_id",
            name="uq_deal_notifications_user_price_history",
        ),
    )
    op.create_index(
        "ix_deal_notifications_user_read_created",
        "deal_notifications",
        ["user_id", "is_read", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_deal_notifications_user_read_created",
        table_name="deal_notifications",
    )
    op.drop_table("deal_notifications")
