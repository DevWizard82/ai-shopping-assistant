"""add retailer ingestion persistence

Revision ID: f6c2d9a1b4e8
Revises: e5b8c1d4f2a6
Create Date: 2026-12-20 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f6c2d9a1b4e8"
down_revision: str | Sequence[str] | None = "e5b8c1d4f2a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add product status, listing URL identity and ingestion tables."""
    op.add_column(
        "products",
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="active",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_products_status",
        "products",
        "status IN ('active', 'provisional')",
    )

    op.add_column(
        "product_listings",
        sa.Column("url_key", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "uq_listing_retailer_url_key",
        "product_listings",
        ["retailer_id", "url_key"],
        unique=True,
        postgresql_where=sa.text("external_id IS NULL"),
    )

    op.create_table(
        "retailer_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("retailer_id", sa.Uuid(), nullable=False),
        sa.Column("source_kind", sa.String(length=30), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("url_key", sa.String(length=64), nullable=False),
        sa.Column("retailer_external_id", sa.String(length=255), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "raw_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("payload_size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "raw_payload_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("extraction_error", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('success', 'partial', 'failed', 'oversized')",
            name="ck_retailer_observation_status",
        ),
        sa.CheckConstraint(
            "length(content_hash) = 64",
            name="ck_retailer_observation_content_hash",
        ),
        sa.CheckConstraint(
            "length(url_key) = 64",
            name="ck_retailer_observation_url_key",
        ),
        sa.CheckConstraint(
            "payload_size_bytes >= 0",
            name="ck_retailer_observation_payload_size",
        ),
        sa.CheckConstraint(
            "status <> 'oversized' OR raw_payload IS NULL",
            name="ck_retailer_observation_oversized_payload",
        ),
        sa.ForeignKeyConstraint(["retailer_id"], ["retailers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "retailer_id",
            "content_hash",
            name="uq_retailer_observation_retailer_content",
        ),
    )
    op.create_index(
        "ix_retailer_observation_retailer_observed",
        "retailer_observations",
        ["retailer_id", "observed_at"],
    )

    op.create_table(
        "ingestion_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("observation_id", sa.Uuid(), nullable=False),
        sa.Column("processor_version", sa.String(length=50), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "extracted",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "field_status",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("content_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('pending', 'succeeded', 'failed')",
            name="ck_ingestion_attempt_status",
        ),
        sa.CheckConstraint(
            "content_fingerprint IS NULL OR length(content_fingerprint) = 64",
            name="ck_ingestion_attempt_fingerprint",
        ),
        sa.ForeignKeyConstraint(
            ["observation_id"],
            ["retailer_observations.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "observation_id",
            "processor_version",
            name="uq_ingestion_attempt_observation_processor",
        ),
    )
    op.create_index(
        "ix_ingestion_attempts_observation_id",
        "ingestion_attempts",
        ["observation_id"],
    )
    op.create_index("ix_ingestion_attempt_status", "ingestion_attempts", ["status"])

    op.create_table(
        "listing_ingestion_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("listing_id", sa.Uuid(), nullable=True),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("outcome", sa.String(length=30), nullable=False),
        sa.Column("family_outcome", sa.String(length=30), nullable=True),
        sa.Column("variant_outcome", sa.String(length=30), nullable=True),
        sa.Column("relation", sa.String(length=40), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column(
            "signals",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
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
            "outcome IN ('attached', 'provisional', 'needs_review', 'skipped', 'failed')",
            name="ck_listing_ingestion_decision_outcome",
        ),
        sa.ForeignKeyConstraint(
            ["attempt_id"], ["ingestion_attempts.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["listing_id"], ["product_listings.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("attempt_id", name="uq_listing_ingestion_decision_attempt"),
    )
    op.create_index(
        "ix_listing_ingestion_decision_listing",
        "listing_ingestion_decisions",
        ["listing_id"],
    )
    op.create_index(
        "ix_listing_ingestion_decision_product",
        "listing_ingestion_decisions",
        ["product_id"],
    )


def downgrade() -> None:
    """Remove ingestion persistence and the A2.7 identity columns."""
    op.drop_index(
        "ix_listing_ingestion_decision_product",
        table_name="listing_ingestion_decisions",
    )
    op.drop_index(
        "ix_listing_ingestion_decision_listing",
        table_name="listing_ingestion_decisions",
    )
    op.drop_table("listing_ingestion_decisions")

    op.drop_index("ix_ingestion_attempt_status", table_name="ingestion_attempts")
    op.drop_index(
        "ix_ingestion_attempts_observation_id",
        table_name="ingestion_attempts",
    )
    op.drop_table("ingestion_attempts")

    op.drop_index(
        "ix_retailer_observation_retailer_observed",
        table_name="retailer_observations",
    )
    op.drop_table("retailer_observations")

    op.drop_index(
        "uq_listing_retailer_url_key",
        table_name="product_listings",
        postgresql_where=sa.text("external_id IS NULL"),
    )
    op.drop_column("product_listings", "url_key")

    op.drop_constraint("ck_products_status", "products", type_="check")
    op.drop_column("products", "status")
