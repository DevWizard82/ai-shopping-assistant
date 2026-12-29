from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.roles import UserRole
from app.db.base import Base

# JSONB on PostgreSQL, plain JSON on SQLite for the fast test suite.
# none_as_null keeps Python None as SQL NULL instead of JSON null, so CHECK
# constraints can distinguish "absent" from a JSON value.
_JSONPayload = JSON(none_as_null=True).with_variant(
    JSONB(none_as_null=True), "postgresql"
)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class UUIDMixin:
    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )


class User(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'curator', 'admin')",
            name="ck_users_role",
        ),
    )

    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    hashed_password: Mapped[str | None] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(150))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    role: Mapped[str] = mapped_column(
        String(20),
        default=UserRole.USER.value,
        server_default=UserRole.USER.value,
        nullable=False,
    )

    shopping_sessions: Mapped[list["ShoppingSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    wishlist_items: Mapped[list["WishlistItem"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    shipping_profiles: Mapped[list["ShippingProfile"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    password_reset_otps: Mapped[list["PasswordResetOtp"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    external_identities: Mapped[list["ExternalIdentity"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class PasswordResetOtp(UUIDMixin, Base):
    __tablename__ = "password_reset_otps"

    __table_args__ = (
        CheckConstraint(
            "attempts >= 0",
            name="ck_password_reset_otps_attempts",
        ),
        Index(
            "ix_password_reset_otps_user_created",
            "user_id",
            "created_at",
        ),
        Index(
            "ix_password_reset_otps_ip_created",
            "requester_ip_hash",
            "created_at",
        ),
        Index("ix_password_reset_otps_expires_at", "expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    otp_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    requester_ip_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="password_reset_otps")


class ExternalIdentity(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "external_identities"

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "subject",
            name="uq_external_identities_provider_subject",
        ),
        CheckConstraint(
            "length(trim(provider)) > 0",
            name="ck_external_identities_provider_not_blank",
        ),
        CheckConstraint(
            "length(trim(subject)) > 0",
            name="ck_external_identities_subject_not_blank",
        ),
        Index("ix_external_identities_user_id", "user_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    email_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="external_identities")


class ConsumedOidcNonce(UUIDMixin, Base):
    __tablename__ = "consumed_oidc_nonces"

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "nonce_hash",
            name="uq_consumed_oidc_nonces_provider_nonce_hash",
        ),
        CheckConstraint(
            "length(trim(provider)) > 0",
            name="ck_consumed_oidc_nonces_provider_not_blank",
        ),
        CheckConstraint(
            "length(trim(nonce_hash)) = 64",
            name="ck_consumed_oidc_nonces_nonce_hash_len",
        ),
        Index("ix_consumed_oidc_nonces_expires_at", "expires_at"),
    )

    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    nonce_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Retailer(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "retailers"

    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    website_url: Mapped[str | None] = mapped_column(String(500))
    country_code: Mapped[str | None] = mapped_column(String(2))
    adapter_slug: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    listings: Mapped[list["ProductListing"]] = relationship(back_populates="retailer")


class Product(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "products"

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'provisional')",
            name="ck_products_status",
        ),
    )

    name: Mapped[str] = mapped_column(String(300), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(150))
    model_number: Mapped[str | None] = mapped_column(String(150))
    category: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)

    # Flexible product specifications.
    attributes: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", nullable=False
    )

    # Derived normalization summary (A2.6). Raw fields above stay authoritative.
    normalized_name: Mapped[str | None] = mapped_column(Text)
    normalized_brand: Mapped[str | None] = mapped_column(String(150))
    manufacturer: Mapped[str | None] = mapped_column(String(150))
    normalization_version: Mapped[str | None] = mapped_column(String(20))
    normalization_rules_rank: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0", nullable=False
    )
    normalization_generation: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0", nullable=False
    )
    normalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    listings: Mapped[list["ProductListing"]] = relationship(back_populates="product")
    wishlist_items: Mapped[list["WishlistItem"]] = relationship(
        back_populates="product"
    )
    attribute_evidence: Mapped[list["ProductAttributeEvidence"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
    )
    identifier_claims: Mapped[list["ProductIdentifierClaim"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
    )


class ProductListing(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "product_listings"

    __table_args__ = (
        UniqueConstraint(
            "retailer_id",
            "external_id",
            name="uq_listing_retailer_external_id",
        ),
        Index(
            "uq_listing_retailer_url_key",
            "retailer_id",
            "url_key",
            unique=True,
            postgresql_where=text("external_id IS NULL"),
        ),
    )

    product_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    retailer_id: Mapped[UUID] = mapped_column(
        ForeignKey("retailers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    external_id: Mapped[str | None] = mapped_column(String(255))
    url_key: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(150))
    category: Mapped[str | None] = mapped_column(String(150))
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(2048))

    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="MAD", nullable=False)

    seller_name: Mapped[str | None] = mapped_column(String(200))
    availability: Mapped[str] = mapped_column(
        String(50), default="unknown", nullable=False
    )
    condition: Mapped[str] = mapped_column(String(50), default="new", nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped["Product"] = relationship(back_populates="listings")
    retailer: Mapped["Retailer"] = relationship(back_populates="listings")
    price_history: Mapped[list["PriceHistory"]] = relationship(
        back_populates="listing",
        order_by="PriceHistory.recorded_at",
        passive_deletes=True,
    )


class PriceHistory(UUIDMixin, Base):
    """One observed listing price with immutable identity snapshots.

    The listing reference is nullable so history survives listing deletion.
    The snapshot columns are plain values, not live foreign keys.
    """

    __tablename__ = "price_history"

    __table_args__ = (
        UniqueConstraint(
            "observation_key",
            name="uq_price_history_observation_key",
        ),
        Index(
            "ix_price_history_listing_observed",
            "listing_reference",
            "observed_at",
        ),
    )

    listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "product_listings.id",
            ondelete="SET NULL",
            name="fk_price_history_listing_id",
        ),
        nullable=True,
        index=True,
    )
    listing_reference: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)

    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    source_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(255))
    retailer_observation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "retailer_observations.id",
            ondelete="SET NULL",
            name="fk_price_history_retailer_observation",
        )
    )
    availability: Mapped[str | None] = mapped_column(String(50))
    condition: Mapped[str | None] = mapped_column(String(50))
    observation_key: Mapped[str] = mapped_column(String(200), nullable=False)

    product_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    retailer_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    product_name: Mapped[str | None] = mapped_column(String(300))
    retailer_name: Mapped[str | None] = mapped_column(String(150))
    listing_title: Mapped[str | None] = mapped_column(String(500))
    listing_url: Mapped[str | None] = mapped_column(String(1000))

    listing: Mapped["ProductListing | None"] = relationship(
        back_populates="price_history"
    )


class ShoppingSession(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "shopping_sessions"

    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )

    query: Mapped[str] = mapped_column(Text, nullable=False)

    budget_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    budget_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), default="MAD", nullable=False)

    preferences: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)

    user: Mapped["User | None"] = relationship(back_populates="shopping_sessions")
    search_results: Mapped[list["SearchResult"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )
    agent_runs: Mapped[list["AgentRun"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )


class SearchResult(UUIDMixin, Base):
    __tablename__ = "search_results"

    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "listing_id",
            name="uq_search_result_session_listing",
        ),
    )

    session_id: Mapped[UUID] = mapped_column(
        ForeignKey("shopping_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("product_listings.id", ondelete="SET NULL"),
        index=True,
    )

    rank: Mapped[int | None] = mapped_column(Integer)
    relevance_score: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)

    # Snapshot of the offer when the search was performed.
    captured_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    captured_currency: Mapped[str | None] = mapped_column(String(3))

    session: Mapped["ShoppingSession"] = relationship(back_populates="search_results")
    listing: Mapped["ProductListing | None"] = relationship()


class WishlistItem(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "wishlist_items"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "product_id",
            name="uq_wishlist_user_product",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user: Mapped["User"] = relationship(back_populates="wishlist_items")
    product: Mapped["Product"] = relationship(back_populates="wishlist_items")


class DealNotification(UUIDMixin, Base):
    """A catalogue price drop delivered to an active user's inbox."""

    __tablename__ = "deal_notifications"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "price_history_id",
            name="uq_deal_notifications_user_price_history",
        ),
        Index(
            "ix_deal_notifications_user_read_created",
            "user_id",
            "is_read",
            "created_at",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("product_listings.id", ondelete="SET NULL")
    )
    price_history_id: Mapped[UUID] = mapped_column(
        ForeignKey("price_history.id", ondelete="CASCADE"), nullable=False
    )

    product_name: Mapped[str] = mapped_column(String(300), nullable=False)
    listing_title: Mapped[str] = mapped_column(String(500), nullable=False)
    retailer_name: Mapped[str | None] = mapped_column(String(150))
    listing_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    previous_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    current_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    is_read: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ShippingProfile(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "shipping_profiles"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    country_code: Mapped[str] = mapped_column(String(2), default="MA", nullable=False)
    city: Mapped[str] = mapped_column(String(150), nullable=False)
    postal_code: Mapped[str | None] = mapped_column(String(20))

    preferred_currency: Mapped[str] = mapped_column(
        String(3), default="MAD", nullable=False
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship(back_populates="shipping_profiles")


class AgentRun(UUIDMixin, Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_agent_runs_status",
        ),
        Index("ix_agent_runs_started_at", "started_at"),
    )

    session_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("shopping_sessions.id", ondelete="CASCADE"),
        index=True,
    )

    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)

    input_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    output_data: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)

    model_name: Mapped[str | None] = mapped_column(String(100))
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    session: Mapped["ShoppingSession | None"] = relationship(
        back_populates="agent_runs"
    )
    steps: Mapped[list["AgentRunStep"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )


class AgentRunStep(UUIDMixin, Base):
    """Audit record of one LLM or tool step within an agent run."""

    __tablename__ = "agent_run_steps"
    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "step_index",
            name="uq_agent_run_steps_run_step",
        ),
        CheckConstraint(
            "kind IN ('llm', 'tool')",
            name="ck_agent_run_steps_kind",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="ck_agent_run_steps_status",
        ),
        CheckConstraint("step_index >= 0", name="ck_agent_run_steps_step_index"),
        CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0",
            name="ck_agent_run_steps_latency",
        ),
        CheckConstraint(
            "input_tokens IS NULL OR input_tokens >= 0",
            name="ck_agent_run_steps_input_tokens",
        ),
        CheckConstraint(
            "output_tokens IS NULL OR output_tokens >= 0",
            name="ck_agent_run_steps_output_tokens",
        ),
        Index("ix_agent_run_steps_run_step", "run_id", "step_index"),
    )

    run_id: Mapped[UUID] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(100))
    tool_call_id: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    arguments: Mapped[dict | None] = mapped_column(_JSONPayload)
    result_summary: Mapped[dict | None] = mapped_column(_JSONPayload)
    error: Mapped[dict | None] = mapped_column(_JSONPayload)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    run: Mapped["AgentRun"] = relationship(back_populates="steps")


class ProductAttributeEvidence(UUIDMixin, Base):
    """Append-only provenance record for one attribute observation."""

    __tablename__ = "product_attribute_evidence"

    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "evidence_hash",
            name="uq_attribute_evidence_product_hash",
        ),
        CheckConstraint(
            "payload_kind IN ('valid', 'invalid')",
            name="ck_attribute_evidence_payload_kind",
        ),
        CheckConstraint(
            "state IN ('explicit', 'extracted', 'manual', 'unknown', 'ambiguous')",
            name="ck_attribute_evidence_state",
        ),
        CheckConstraint(
            "(payload_kind = 'valid' AND canonical_values IS NOT NULL "
            "AND is_complete IS NOT NULL AND invalid_reason IS NULL) OR "
            "(payload_kind = 'invalid' AND canonical_values IS NULL "
            "AND is_complete IS NULL AND invalid_reason IS NOT NULL)",
            name="ck_attribute_evidence_payload_shape",
        ),
        CheckConstraint(
            "(text_span_start IS NULL AND text_span_end IS NULL) OR "
            "(text_span_start >= 0 AND text_span_end > text_span_start)",
            name="ck_attribute_evidence_span",
        ),
        CheckConstraint(
            "state <> 'manual' OR last_generation IS NULL",
            name="ck_attribute_evidence_manual_generation",
        ),
        CheckConstraint(
            "superseded_at IS NULL OR state = 'manual'",
            name="ck_attribute_evidence_superseded_manual",
        ),
        Index(
            "ix_attribute_evidence_product_key_generation",
            "product_id",
            "attribute_key",
            "last_generation",
        ),
        Index("ix_attribute_evidence_listing_id", "listing_id"),
    )

    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    attribute_key: Mapped[str] = mapped_column(String(150), nullable=False)
    listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("product_listings.id", ondelete="SET NULL")
    )

    payload_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    source_field: Mapped[str] = mapped_column(String(150), nullable=False)
    text_span_start: Mapped[int | None] = mapped_column(Integer)
    text_span_end: Mapped[int | None] = mapped_column(Integer)

    raw_text: Mapped[object] = mapped_column(_JSONPayload, nullable=False)
    canonical_values: Mapped[list | None] = mapped_column(_JSONPayload)
    is_complete: Mapped[bool | None] = mapped_column(Boolean)
    invalid_reason: Mapped[str | None] = mapped_column(Text)

    codec_version: Mapped[str] = mapped_column(String(10), nullable=False)
    normalization_version: Mapped[str] = mapped_column(String(20), nullable=False)
    last_generation: Mapped[int | None] = mapped_column(BigInteger)
    evidence_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped["Product"] = relationship(back_populates="attribute_evidence")


class ProductIdentifierClaim(UUIDMixin, TimestampMixin, Base):
    """A GTIN or MPN claim for one product, with no cross-product uniqueness."""

    __tablename__ = "product_identifiers"

    __table_args__ = (
        CheckConstraint(
            "scheme IN ('gtin', 'mpn')",
            name="ck_product_identifier_scheme",
        ),
        CheckConstraint(
            "scheme <> 'gtin' OR (role IS NOT NULL AND manufacturer_scope IS NULL)",
            name="ck_product_identifier_gtin_shape",
        ),
        CheckConstraint(
            "scheme <> 'mpn' OR role IS NULL",
            name="ck_product_identifier_mpn_shape",
        ),
        CheckConstraint(
            "role IS NULL OR role IN ('unit', 'multipack', 'case', 'unknown')",
            name="ck_product_identifier_role",
        ),
        Index(
            "uq_product_identifier_gtin",
            "product_id",
            "value",
            "role",
            unique=True,
            postgresql_where=text("scheme = 'gtin'"),
        ),
        Index(
            "uq_product_identifier_mpn_scoped",
            "product_id",
            "value",
            "manufacturer_scope",
            unique=True,
            postgresql_where=text("scheme = 'mpn' AND manufacturer_scope IS NOT NULL"),
        ),
        Index(
            "uq_product_identifier_mpn_unscoped",
            "product_id",
            "value",
            unique=True,
            postgresql_where=text("scheme = 'mpn' AND manufacturer_scope IS NULL"),
        ),
        Index("ix_product_identifier_scheme_value", "scheme", "value"),
    )

    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    scheme: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[str] = mapped_column(String(64), nullable=False)
    original_value: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str | None] = mapped_column(String(20))
    manufacturer_scope: Mapped[str | None] = mapped_column(String(150))
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    normalization_version: Mapped[str] = mapped_column(String(20), nullable=False)
    last_generation: Mapped[int | None] = mapped_column(BigInteger)

    product: Mapped["Product"] = relationship(back_populates="identifier_claims")
    evidence: Mapped[list["ProductIdentifierEvidence"]] = relationship(
        back_populates="identifier",
        cascade="all, delete-orphan",
    )


class ProductIdentifierEvidence(UUIDMixin, Base):
    """Append-only provenance record for one identifier claim."""

    __tablename__ = "product_identifier_evidence"

    __table_args__ = (
        UniqueConstraint(
            "identifier_id",
            "evidence_hash",
            name="uq_identifier_evidence_identifier_hash",
        ),
        CheckConstraint(
            "state IN ('explicit', 'extracted', 'manual', 'unknown', 'ambiguous')",
            name="ck_identifier_evidence_state",
        ),
        CheckConstraint(
            "(text_span_start IS NULL AND text_span_end IS NULL) OR "
            "(text_span_start >= 0 AND text_span_end > text_span_start)",
            name="ck_identifier_evidence_span",
        ),
        CheckConstraint(
            "state <> 'manual' OR generation IS NULL",
            name="ck_identifier_evidence_manual_generation",
        ),
        CheckConstraint(
            "superseded_at IS NULL OR state = 'manual'",
            name="ck_identifier_evidence_superseded_manual",
        ),
        Index(
            "ix_identifier_evidence_identifier_state_superseded",
            "identifier_id",
            "state",
            "superseded_at",
        ),
        Index("ix_identifier_evidence_listing_id", "listing_id"),
    )

    identifier_id: Mapped[UUID] = mapped_column(
        ForeignKey("product_identifiers.id", ondelete="CASCADE"),
        nullable=False,
    )
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    source_field: Mapped[str] = mapped_column(String(150), nullable=False)
    listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("product_listings.id", ondelete="SET NULL")
    )
    text_span_start: Mapped[int | None] = mapped_column(Integer)
    text_span_end: Mapped[int | None] = mapped_column(Integer)
    raw_text: Mapped[str | None] = mapped_column(Text)
    codec_version: Mapped[str] = mapped_column(String(10), nullable=False)
    evidence_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    generation: Mapped[int | None] = mapped_column(BigInteger)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    identifier: Mapped["ProductIdentifierClaim"] = relationship(
        back_populates="evidence"
    )


class ProductIdentifierObservation(UUIDMixin, Base):
    """A rejected identifier observation retained for audit and reprocessing.

    These rows are never claims: active reconstruction exposes them only as
    ``VariantIdentifiers.rejected``.
    """

    __tablename__ = "product_identifier_observations"

    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "observation_hash",
            name="uq_identifier_observation_product_hash",
        ),
        CheckConstraint(
            "scheme IN ('gtin', 'mpn', 'asin', 'retailer_sku')",
            name="ck_identifier_observation_scheme",
        ),
        CheckConstraint(
            "(text_span_start IS NULL AND text_span_end IS NULL) OR "
            "(text_span_start >= 0 AND text_span_end > text_span_start)",
            name="ck_identifier_observation_span",
        ),
        Index(
            "ix_identifier_observation_product_generation",
            "product_id",
            "generation",
        ),
        Index("ix_identifier_observation_listing_id", "listing_id"),
    )

    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("product_listings.id", ondelete="SET NULL")
    )
    scheme: Mapped[str] = mapped_column(String(20), nullable=False)
    original_value: Mapped[str] = mapped_column(String(255), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    source_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    source_field: Mapped[str] = mapped_column(String(150), nullable=False)
    text_span_start: Mapped[int | None] = mapped_column(Integer)
    text_span_end: Mapped[int | None] = mapped_column(Integer)
    normalization_version: Mapped[str] = mapped_column(String(20), nullable=False)
    generation: Mapped[int] = mapped_column(BigInteger, nullable=False)
    observation_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class RetailerObservation(UUIDMixin, Base):
    """Distinct fetched retailer content, idempotent by content hash."""

    __tablename__ = "retailer_observations"

    __table_args__ = (
        UniqueConstraint(
            "retailer_id",
            "content_hash",
            name="uq_retailer_observation_retailer_content",
        ),
        CheckConstraint(
            "status IN ('success', 'partial', 'failed', 'oversized')",
            name="ck_retailer_observation_status",
        ),
        CheckConstraint(
            "length(content_hash) = 64",
            name="ck_retailer_observation_content_hash",
        ),
        CheckConstraint(
            "length(url_key) = 64",
            name="ck_retailer_observation_url_key",
        ),
        CheckConstraint(
            "payload_size_bytes >= 0",
            name="ck_retailer_observation_payload_size",
        ),
        CheckConstraint(
            "status <> 'oversized' OR raw_payload IS NULL",
            name="ck_retailer_observation_oversized_payload",
        ),
        Index(
            "ix_retailer_observation_retailer_observed",
            "retailer_id",
            "observed_at",
        ),
    )

    retailer_id: Mapped[UUID] = mapped_column(
        ForeignKey("retailers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    url_key: Mapped[str] = mapped_column(String(64), nullable=False)
    retailer_external_id: Mapped[str | None] = mapped_column(String(255))
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[object | None] = mapped_column(_JSONPayload)
    payload_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_payload_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    extraction_error: Mapped[str | None] = mapped_column(Text)


class IngestionAttempt(UUIDMixin, TimestampMixin, Base):
    """One processing run of an observation for a processor version."""

    __tablename__ = "ingestion_attempts"

    __table_args__ = (
        UniqueConstraint(
            "observation_id",
            "processor_version",
            name="uq_ingestion_attempt_observation_processor",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'succeeded', 'failed')",
            name="ck_ingestion_attempt_status",
        ),
        CheckConstraint(
            "stage IN ('association', 'normalization', 'finalization', 'done')",
            name="ck_ingestion_attempt_stage",
        ),
        CheckConstraint(
            "content_fingerprint IS NULL OR length(content_fingerprint) = 64",
            name="ck_ingestion_attempt_fingerprint",
        ),
        Index("ix_ingestion_attempt_status", "status"),
        Index(
            "ix_ingestion_attempt_claim",
            "status",
            "lease_expires_at",
        ),
    )

    observation_id: Mapped[UUID] = mapped_column(
        ForeignKey("retailer_observations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    processor_version: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", nullable=False
    )
    extracted: Mapped[object | None] = mapped_column(_JSONPayload)
    field_status: Mapped[object | None] = mapped_column(_JSONPayload)
    content_fingerprint: Mapped[str | None] = mapped_column(String(64))
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    worker_token: Mapped[str | None] = mapped_column(String(64))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim_generation: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0", nullable=False
    )
    stage: Mapped[str] = mapped_column(
        String(20), default="association", server_default="association", nullable=False
    )
    normalization_completed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )


class ListingIngestionDecision(UUIDMixin, TimestampMixin, Base):
    """The single persisted outcome of one ingestion attempt."""

    __tablename__ = "listing_ingestion_decisions"

    __table_args__ = (
        UniqueConstraint("attempt_id", name="uq_listing_ingestion_decision_attempt"),
        CheckConstraint(
            "outcome IN ('attached', 'provisional', 'needs_review', 'skipped', 'failed')",
            name="ck_listing_ingestion_decision_outcome",
        ),
        Index("ix_listing_ingestion_decision_listing", "listing_id"),
        Index("ix_listing_ingestion_decision_product", "product_id"),
    )

    attempt_id: Mapped[UUID] = mapped_column(
        ForeignKey("ingestion_attempts.id", ondelete="CASCADE"),
        nullable=False,
    )
    listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("product_listings.id", ondelete="SET NULL")
    )
    product_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL")
    )
    outcome: Mapped[str] = mapped_column(String(30), nullable=False)
    family_outcome: Mapped[str | None] = mapped_column(String(30))
    variant_outcome: Mapped[str | None] = mapped_column(String(30))
    relation: Mapped[str | None] = mapped_column(String(40))
    explanation: Mapped[str | None] = mapped_column(Text)
    signals: Mapped[dict] = mapped_column(_JSONPayload, default=dict, nullable=False)


class LandedCostEstimate(UUIDMixin, TimestampMixin, Base):
    """An immutable landed-cost calculation captured at request time.

    Summary columns are convenient for queries; the JSON snapshots are the
    authoritative exact record, including decimal strings and rule/FX versions.
    """

    __tablename__ = "landed_cost_estimates"

    __table_args__ = (
        CheckConstraint(
            "status IN ('complete', 'partial', 'unavailable')",
            name="ck_landed_cost_estimates_status",
        ),
        Index("ix_landed_cost_estimates_user_created", "user_id", "created_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    listing_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("product_listings.id", ondelete="SET NULL"),
        index=True,
    )

    status: Mapped[str] = mapped_column(String(20), nullable=False)
    display_currency: Mapped[str] = mapped_column(
        String(3), default="MAD", nullable=False
    )

    item_price_amount: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)
    item_price_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    known_subtotal_amount: Mapped[Decimal | None] = mapped_column(Numeric())
    estimated_subtotal_amount: Mapped[Decimal | None] = mapped_column(
        Numeric()
    )
    exact_total_amount: Mapped[Decimal | None] = mapped_column(Numeric())
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric())

    calculator_version: Mapped[str] = mapped_column(String(20), nullable=False)
    rounding_scale: Mapped[int] = mapped_column(Integer, nullable=False)
    rounding_mode: Mapped[str] = mapped_column(String(30), nullable=False)

    input_snapshot: Mapped[dict] = mapped_column(_JSONPayload, nullable=False)
    calculation_snapshot: Mapped[dict] = mapped_column(_JSONPayload, nullable=False)
