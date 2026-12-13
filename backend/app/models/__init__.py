
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from decimal import Decimal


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

    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    hashed_password: Mapped[str | None] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(150))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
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



class Retailer(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "retailers"

    name: Mapped[str] = mapped_column(
        String(150), unique=True, nullable=False
    )
    website_url: Mapped[str | None] = mapped_column(String(500))
    country_code: Mapped[str | None] = mapped_column(String(2))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    listings: Mapped[list["ProductListing"]] = relationship(
        back_populates="retailer"
    )




class Product(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "products"

    name: Mapped[str] = mapped_column(String(300), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(150))
    model_number: Mapped[str | None] = mapped_column(String(150))
    category: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)

    # Flexible product specifications.
    attributes: Mapped[dict] = mapped_column(
        JSON, default=dict, nullable=False
    )

    listings: Mapped[list["ProductListing"]] = relationship(
        back_populates="product"
    )
    wishlist_items: Mapped[list["WishlistItem"]] = relationship(
        back_populates="product"
    )



class ProductListing(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "product_listings"

    __table_args__ = (
        UniqueConstraint(
            "retailer_id",
            "external_id",
            name="uq_listing_retailer_external_id",
        ),
    )

    product_id: Mapped[UUID] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    retailer_id: Mapped[UUID] = mapped_column(
        ForeignKey("retailers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    external_id: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)

    price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    currency: Mapped[str] = mapped_column(
        String(3), default="MAD", nullable=False
    )

    seller_name: Mapped[str | None] = mapped_column(String(200))
    availability: Mapped[str] = mapped_column(
        String(50), default="unknown", nullable=False
    )
    condition: Mapped[str] = mapped_column(
        String(50), default="new", nullable=False
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    product: Mapped["Product"] = relationship(
        back_populates="listings"
    )
    retailer: Mapped["Retailer"] = relationship(
        back_populates="listings"
    )
    price_history: Mapped[list["PriceHistory"]] = relationship(
        back_populates="listing",
        cascade="all, delete-orphan",
        order_by="PriceHistory.recorded_at",
    )


class PriceHistory(UUIDMixin, Base):
    __tablename__ = "price_history"

    listing_id: Mapped[UUID] = mapped_column(
        ForeignKey("product_listings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    listing: Mapped["ProductListing"] = relationship(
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
    currency: Mapped[str] = mapped_column(
        String(3), default="MAD", nullable=False
    )

    preferences: Mapped[dict] = mapped_column(
        JSON, default=dict, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(50), default="pending", nullable=False
    )

    user: Mapped["User | None"] = relationship(
        back_populates="shopping_sessions"
    )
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

    session: Mapped["ShoppingSession"] = relationship(
        back_populates="search_results"
    )
    listing: Mapped["ProductListing | None"] = relationship()



class WishlistItem(UUIDMixin, Base):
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

    user: Mapped["User"] = relationship(
        back_populates="wishlist_items"
    )
    product: Mapped["Product"] = relationship(
        back_populates="wishlist_items"
    )




class ShippingProfile(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "shipping_profiles"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    country_code: Mapped[str] = mapped_column(
        String(2), default="MA", nullable=False
    )
    city: Mapped[str] = mapped_column(String(150), nullable=False)
    postal_code: Mapped[str | None] = mapped_column(String(20))

    preferred_currency: Mapped[str] = mapped_column(
        String(3), default="MAD", nullable=False
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    user: Mapped["User"] = relationship(
        back_populates="shipping_profiles"
    )




class AgentRun(UUIDMixin, Base):
    __tablename__ = "agent_runs"

    session_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("shopping_sessions.id", ondelete="CASCADE"),
        index=True,
    )

    agent_name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(50), default="pending", nullable=False
    )

    input_data: Mapped[dict] = mapped_column(
        JSON, default=dict, nullable=False
    )
    output_data: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)

    model_name: Mapped[str | None] = mapped_column(String(100))
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    session: Mapped["ShoppingSession | None"] = relationship(
        back_populates="agent_runs"
    )
