"""allow retailer listings without canonical product association

Revision ID: s1t2u3v4w5x6
Revises: r9s0t1u2v3w4
Create Date: 2026-12-29 16:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "s1t2u3v4w5x6"
down_revision: str | Sequence[str] | None = "r9s0t1u2v3w4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "product_listings",
        "product_id",
        existing_type=sa.Uuid(),
        nullable=True,
    )
    op.add_column(
        "product_listings",
        sa.Column("brand", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "product_listings",
        sa.Column("category", sa.String(length=150), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE product_listings AS listing "
            "SET brand = product.brand, category = product.category "
            "FROM products AS product "
            "WHERE listing.product_id = product.id"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    unmatched = bind.execute(
        sa.text("SELECT count(*) FROM product_listings WHERE product_id IS NULL")
    ).scalar_one()
    if unmatched:
        raise RuntimeError(
            "Cannot restore required product_id while unmatched retailer listings exist"
        )

    op.drop_column("product_listings", "category")
    op.drop_column("product_listings", "brand")
    op.alter_column(
        "product_listings",
        "product_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )