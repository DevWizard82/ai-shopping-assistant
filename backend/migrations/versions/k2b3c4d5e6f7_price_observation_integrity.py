"""price observation integrity

Revision ID: k2b3c4d5e6f7
Revises: j1a2b3c4d5e6
Create Date: 2026-12-22 00:00:00.000000

Downgrade restores the old cascading schema and therefore deletes retained
history rows whose listing no longer exists. Upgrade preserves every row.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.domain.pricing import PriceSource, build_observation_key

revision: str = "k2b3c4d5e6f7"
down_revision: str | Sequence[str] | None = "j1a2b3c4d5e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "price_history"


def upgrade() -> None:
    """Add provenance, identity snapshots, dedupe keys and retention."""
    op.add_column(TABLE, sa.Column("listing_reference", sa.Uuid(), nullable=True))
    op.add_column(TABLE, sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(TABLE, sa.Column("source_kind", sa.String(length=30), nullable=True))
    op.add_column(TABLE, sa.Column("source_reference", sa.String(length=255), nullable=True))
    op.add_column(TABLE, sa.Column("retailer_observation_id", sa.Uuid(), nullable=True))
    op.add_column(TABLE, sa.Column("availability", sa.String(length=50), nullable=True))
    op.add_column(TABLE, sa.Column("condition", sa.String(length=50), nullable=True))
    op.add_column(TABLE, sa.Column("observation_key", sa.String(length=200), nullable=True))
    op.add_column(TABLE, sa.Column("product_id", sa.Uuid(), nullable=True))
    op.add_column(TABLE, sa.Column("retailer_id", sa.Uuid(), nullable=True))
    op.add_column(TABLE, sa.Column("product_name", sa.String(length=300), nullable=True))
    op.add_column(TABLE, sa.Column("retailer_name", sa.String(length=150), nullable=True))
    op.add_column(TABLE, sa.Column("listing_title", sa.String(length=500), nullable=True))
    op.add_column(TABLE, sa.Column("listing_url", sa.String(length=1000), nullable=True))

    op.execute(
        """
        UPDATE price_history AS ph
        SET product_id = pl.product_id,
            retailer_id = pl.retailer_id,
            listing_title = pl.title,
            listing_url = pl.url,
            product_name = p.name,
            retailer_name = r.name
        FROM product_listings AS pl
        JOIN products AS p ON p.id = pl.product_id
        JOIN retailers AS r ON r.id = pl.retailer_id
        WHERE ph.listing_id = pl.id
        """
    )
    op.execute("UPDATE price_history SET listing_reference = listing_id")
    op.execute("UPDATE price_history SET observed_at = recorded_at")
    op.execute("UPDATE price_history SET source_kind = 'legacy'")

    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT id, listing_id, recorded_at, price, currency "
            "FROM price_history ORDER BY listing_id, recorded_at, id"
        )
    ).fetchall()
    seen: set[str] = set()
    for row in rows:
        base = build_observation_key(
            listing_id=row.listing_id,
            observed_at=row.recorded_at,
            price=row.price,
            currency=row.currency,
            source_kind=PriceSource.LEGACY,
        )
        key = base
        if key in seen:
            # Preserve indistinguishable legacy rows instead of deleting them.
            key = f"{base}:legacy:{row.id}"
        seen.add(key)
        bind.execute(
            sa.text("UPDATE price_history SET observation_key = :key WHERE id = :id"),
            {"key": key, "id": row.id},
        )

    op.alter_column(TABLE, "listing_reference", nullable=False)
    op.alter_column(TABLE, "observed_at", nullable=False)
    op.alter_column(TABLE, "source_kind", nullable=False)
    op.alter_column(TABLE, "observation_key", nullable=False)

    op.create_index(
        op.f("ix_price_history_observed_at"),
        TABLE,
        ["observed_at"],
        unique=False,
    )
    op.create_index(
        "ix_price_history_listing_observed",
        TABLE,
        ["listing_reference", "observed_at"],
        unique=False,
    )
    op.create_unique_constraint(
        "uq_price_history_observation_key",
        TABLE,
        ["observation_key"],
    )

    op.drop_constraint(
        "price_history_listing_id_fkey",
        TABLE,
        type_="foreignkey",
    )
    op.alter_column(TABLE, "listing_id", nullable=True)
    op.create_foreign_key(
        "fk_price_history_listing_id",
        TABLE,
        "product_listings",
        ["listing_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_price_history_retailer_observation",
        TABLE,
        "retailer_observations",
        ["retailer_observation_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Restore the cascading schema, dropping retained orphan history."""
    op.drop_constraint(
        "fk_price_history_retailer_observation",
        TABLE,
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_price_history_listing_id",
        TABLE,
        type_="foreignkey",
    )
    op.execute("DELETE FROM price_history WHERE listing_id IS NULL")
    op.alter_column(TABLE, "listing_id", nullable=False)
    op.create_foreign_key(
        None,
        TABLE,
        "product_listings",
        ["listing_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint(
        "uq_price_history_observation_key",
        TABLE,
        type_="unique",
    )
    op.drop_index("ix_price_history_listing_observed", table_name=TABLE)
    op.drop_index(op.f("ix_price_history_observed_at"), table_name=TABLE)

    for column in (
        "listing_url",
        "listing_title",
        "retailer_name",
        "product_name",
        "retailer_id",
        "product_id",
        "observation_key",
        "condition",
        "availability",
        "retailer_observation_id",
        "source_reference",
        "source_kind",
        "observed_at",
        "listing_reference",
    ):
        op.drop_column(TABLE, column)
