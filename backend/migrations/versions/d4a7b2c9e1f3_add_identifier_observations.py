"""add rejected identifier observations

Revision ID: d4a7b2c9e1f3
Revises: c3f8a1d92b47
Create Date: 2026-12-20 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4a7b2c9e1f3"
down_revision: str | Sequence[str] | None = "c3f8a1d92b47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Persist rejected identifier observations without creating claims."""
    op.create_table(
        "product_identifier_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("listing_id", sa.Uuid(), nullable=True),
        sa.Column("scheme", sa.String(length=20), nullable=False),
        sa.Column("original_value", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("source_kind", sa.String(length=30), nullable=False),
        sa.Column("source_field", sa.String(length=150), nullable=False),
        sa.Column("text_span_start", sa.Integer(), nullable=True),
        sa.Column("text_span_end", sa.Integer(), nullable=True),
        sa.Column("normalization_version", sa.String(length=20), nullable=False),
        sa.Column("generation", sa.BigInteger(), nullable=False),
        sa.Column("observation_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "observed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "scheme IN ('gtin', 'mpn', 'asin', 'retailer_sku')",
            name="ck_identifier_observation_scheme",
        ),
        sa.CheckConstraint(
            "(text_span_start IS NULL AND text_span_end IS NULL) OR "
            "(text_span_start >= 0 AND text_span_end > text_span_start)",
            name="ck_identifier_observation_span",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["listing_id"], ["product_listings.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id",
            "observation_hash",
            name="uq_identifier_observation_product_hash",
        ),
    )
    op.create_index(
        "ix_identifier_observation_product_generation",
        "product_identifier_observations",
        ["product_id", "generation"],
    )
    op.create_index(
        "ix_identifier_observation_listing_id",
        "product_identifier_observations",
        ["listing_id"],
    )


def downgrade() -> None:
    """Remove rejected identifier observations."""
    op.drop_index(
        "ix_identifier_observation_listing_id",
        table_name="product_identifier_observations",
    )
    op.drop_index(
        "ix_identifier_observation_product_generation",
        table_name="product_identifier_observations",
    )
    op.drop_table("product_identifier_observations")
