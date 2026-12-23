"""add normalization persistence

Revision ID: c3f8a1d92b47
Revises: b1f4c7a29d10
Create Date: 2026-12-20 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3f8a1d92b47"
down_revision: str | Sequence[str] | None = "b1f4c7a29d10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add normalized product fields and evidence/identifier tables."""
    op.add_column("products", sa.Column("normalized_name", sa.Text(), nullable=True))
    op.add_column(
        "products", sa.Column("normalized_brand", sa.String(length=150), nullable=True)
    )
    op.add_column(
        "products", sa.Column("manufacturer", sa.String(length=150), nullable=True)
    )
    op.add_column(
        "products",
        sa.Column("normalization_version", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column(
            "normalization_rules_rank",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "normalization_generation",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "products",
        sa.Column("normalized_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "product_attribute_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("attribute_key", sa.String(length=150), nullable=False),
        sa.Column("listing_id", sa.Uuid(), nullable=True),
        sa.Column("payload_kind", sa.String(length=20), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("source_kind", sa.String(length=30), nullable=False),
        sa.Column("source_field", sa.String(length=150), nullable=False),
        sa.Column("text_span_start", sa.Integer(), nullable=True),
        sa.Column("text_span_end", sa.Integer(), nullable=True),
        sa.Column(
            "raw_text",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "canonical_values",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("is_complete", sa.Boolean(), nullable=True),
        sa.Column("invalid_reason", sa.Text(), nullable=True),
        sa.Column("codec_version", sa.String(length=10), nullable=False),
        sa.Column("normalization_version", sa.String(length=20), nullable=False),
        sa.Column("last_generation", sa.BigInteger(), nullable=True),
        sa.Column("evidence_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "observed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "payload_kind IN ('valid', 'invalid')",
            name="ck_attribute_evidence_payload_kind",
        ),
        sa.CheckConstraint(
            "state IN ('explicit', 'extracted', 'manual', 'unknown', 'ambiguous')",
            name="ck_attribute_evidence_state",
        ),
        sa.CheckConstraint(
            "(payload_kind = 'valid' AND canonical_values IS NOT NULL "
            "AND jsonb_typeof(canonical_values) = 'array' "
            "AND is_complete IS NOT NULL AND invalid_reason IS NULL) OR "
            "(payload_kind = 'invalid' AND canonical_values IS NULL "
            "AND is_complete IS NULL AND invalid_reason IS NOT NULL)",
            name="ck_attribute_evidence_payload_shape",
        ),
        sa.CheckConstraint(
            "(payload_kind = 'valid' AND jsonb_typeof(raw_text) = 'array') OR "
            "(payload_kind = 'invalid' AND jsonb_typeof(raw_text) = 'string')",
            name="ck_attribute_evidence_raw_text_shape",
        ),
        sa.CheckConstraint(
            "(text_span_start IS NULL AND text_span_end IS NULL) OR "
            "(text_span_start >= 0 AND text_span_end > text_span_start)",
            name="ck_attribute_evidence_span",
        ),
        sa.CheckConstraint(
            "state <> 'manual' OR last_generation IS NULL",
            name="ck_attribute_evidence_manual_generation",
        ),
        sa.CheckConstraint(
            "superseded_at IS NULL OR state = 'manual'",
            name="ck_attribute_evidence_superseded_manual",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["listing_id"], ["product_listings.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "product_id",
            "evidence_hash",
            name="uq_attribute_evidence_product_hash",
        ),
    )
    op.create_index(
        "ix_attribute_evidence_product_key_generation",
        "product_attribute_evidence",
        ["product_id", "attribute_key", "last_generation"],
    )
    op.create_index(
        "ix_attribute_evidence_listing_id",
        "product_attribute_evidence",
        ["listing_id"],
    )

    op.create_table(
        "product_identifiers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("scheme", sa.String(length=20), nullable=False),
        sa.Column("value", sa.String(length=64), nullable=False),
        sa.Column("original_value", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=True),
        sa.Column("manufacturer_scope", sa.String(length=150), nullable=True),
        sa.Column("is_valid", sa.Boolean(), nullable=False),
        sa.Column("normalization_version", sa.String(length=20), nullable=False),
        sa.Column("last_generation", sa.BigInteger(), nullable=True),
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
            "scheme IN ('gtin', 'mpn')",
            name="ck_product_identifier_scheme",
        ),
        sa.CheckConstraint(
            "scheme <> 'gtin' OR (role IS NOT NULL AND manufacturer_scope IS NULL)",
            name="ck_product_identifier_gtin_shape",
        ),
        sa.CheckConstraint(
            "scheme <> 'mpn' OR role IS NULL",
            name="ck_product_identifier_mpn_shape",
        ),
        sa.CheckConstraint(
            "role IS NULL OR role IN ('unit', 'multipack', 'case', 'unknown')",
            name="ck_product_identifier_role",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_product_identifier_gtin",
        "product_identifiers",
        ["product_id", "value", "role"],
        unique=True,
        postgresql_where=sa.text("scheme = 'gtin'"),
    )
    op.create_index(
        "uq_product_identifier_mpn_scoped",
        "product_identifiers",
        ["product_id", "value", "manufacturer_scope"],
        unique=True,
        postgresql_where=sa.text("scheme = 'mpn' AND manufacturer_scope IS NOT NULL"),
    )
    op.create_index(
        "uq_product_identifier_mpn_unscoped",
        "product_identifiers",
        ["product_id", "value"],
        unique=True,
        postgresql_where=sa.text("scheme = 'mpn' AND manufacturer_scope IS NULL"),
    )
    op.create_index(
        "ix_product_identifier_scheme_value",
        "product_identifiers",
        ["scheme", "value"],
    )

    op.create_table(
        "product_identifier_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("identifier_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("source_kind", sa.String(length=30), nullable=False),
        sa.Column("source_field", sa.String(length=150), nullable=False),
        sa.Column("listing_id", sa.Uuid(), nullable=True),
        sa.Column("text_span_start", sa.Integer(), nullable=True),
        sa.Column("text_span_end", sa.Integer(), nullable=True),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("codec_version", sa.String(length=10), nullable=False),
        sa.Column("evidence_hash", sa.String(length=64), nullable=False),
        sa.Column("generation", sa.BigInteger(), nullable=True),
        sa.Column(
            "observed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "state IN ('explicit', 'extracted', 'manual', 'unknown', 'ambiguous')",
            name="ck_identifier_evidence_state",
        ),
        sa.CheckConstraint(
            "(text_span_start IS NULL AND text_span_end IS NULL) OR "
            "(text_span_start >= 0 AND text_span_end > text_span_start)",
            name="ck_identifier_evidence_span",
        ),
        sa.CheckConstraint(
            "state <> 'manual' OR generation IS NULL",
            name="ck_identifier_evidence_manual_generation",
        ),
        sa.CheckConstraint(
            "superseded_at IS NULL OR state = 'manual'",
            name="ck_identifier_evidence_superseded_manual",
        ),
        sa.ForeignKeyConstraint(
            ["identifier_id"], ["product_identifiers.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["listing_id"], ["product_listings.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "identifier_id",
            "evidence_hash",
            name="uq_identifier_evidence_identifier_hash",
        ),
    )
    op.create_index(
        "ix_identifier_evidence_identifier_state_superseded",
        "product_identifier_evidence",
        ["identifier_id", "state", "superseded_at"],
    )
    op.create_index(
        "ix_identifier_evidence_listing_id",
        "product_identifier_evidence",
        ["listing_id"],
    )


def downgrade() -> None:
    """Remove normalization persistence."""
    op.drop_index(
        "ix_identifier_evidence_listing_id",
        table_name="product_identifier_evidence",
    )
    op.drop_index(
        "ix_identifier_evidence_identifier_state_superseded",
        table_name="product_identifier_evidence",
    )
    op.drop_table("product_identifier_evidence")

    op.drop_index(
        "ix_product_identifier_scheme_value",
        table_name="product_identifiers",
    )
    op.drop_index(
        "uq_product_identifier_mpn_unscoped",
        table_name="product_identifiers",
        postgresql_where=sa.text("scheme = 'mpn' AND manufacturer_scope IS NULL"),
    )
    op.drop_index(
        "uq_product_identifier_mpn_scoped",
        table_name="product_identifiers",
        postgresql_where=sa.text("scheme = 'mpn' AND manufacturer_scope IS NOT NULL"),
    )
    op.drop_index(
        "uq_product_identifier_gtin",
        table_name="product_identifiers",
        postgresql_where=sa.text("scheme = 'gtin'"),
    )
    op.drop_table("product_identifiers")

    op.drop_index(
        "ix_attribute_evidence_listing_id",
        table_name="product_attribute_evidence",
    )
    op.drop_index(
        "ix_attribute_evidence_product_key_generation",
        table_name="product_attribute_evidence",
    )
    op.drop_table("product_attribute_evidence")

    op.drop_column("products", "normalized_at")
    op.drop_column("products", "normalization_generation")
    op.drop_column("products", "normalization_rules_rank")
    op.drop_column("products", "normalization_version")
    op.drop_column("products", "manufacturer")
    op.drop_column("products", "normalized_brand")
    op.drop_column("products", "normalized_name")
