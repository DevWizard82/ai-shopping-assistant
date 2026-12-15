"""PostgreSQL schema, constraint and relationship tests.

These tests verify what migrations actually produce in PostgreSQL: the tables,
unique and foreign-key constraints, ``ON DELETE`` behaviour, numeric and
timezone types. SQLite does not enforce foreign keys by default, so none of this
is covered by the fast unit suite.
"""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base
from app.models import (
    AgentRun,
    Product,
    ProductListing,
    Retailer,
    SearchResult,
    ShippingProfile,
    ShoppingSession,
    User,
    WishlistItem,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _expected_migration_head() -> str:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None
    return head


async def _scalar(session, statement: str, **parameters):
    result = await session.execute(text(statement), parameters)
    return result.scalar_one()


async def _build_listing(session) -> ProductListing:
    retailer = Retailer(name=f"retailer-{uuid4()}", is_active=True)
    product = Product(name="Test product", attributes={})
    session.add_all([retailer, product])
    await session.commit()

    listing = ProductListing(
        product_id=product.id,
        retailer_id=retailer.id,
        external_id="external-1",
        title="Test listing",
        url="https://example.com/listing",
        price=Decimal("1234.56"),
        availability="in_stock",
        condition="new",
    )
    session.add(listing)
    await session.commit()
    return listing


async def test_database_is_at_the_current_migration_head(engine):
    async with engine.connect() as connection:
        current = (
            await connection.execute(text("SELECT version_num FROM alembic_version"))
        ).scalar_one()

    assert current == _expected_migration_head()


async def test_migrated_schema_matches_the_models(engine):
    async with engine.connect() as connection:
        tables = set(
            (
                await connection.execute(
                    text(
                        "SELECT tablename FROM pg_tables "
                        "WHERE schemaname = 'public'"
                    )
                )
            )
            .scalars()
            .all()
        )

    assert tables - {"alembic_version"} == set(Base.metadata.tables)


async def test_wishlist_timestamp_migration_added_not_null_columns(db_session):
    columns = (
        (
            await db_session.execute(
                text(
                    "SELECT column_name, is_nullable FROM information_schema.columns "
                    "WHERE table_name = 'wishlist_items' "
                    "AND column_name IN ('created_at', 'updated_at')"
                )
            )
        )
        .all()
    )

    assert {name: nullable for name, nullable in columns} == {
        "created_at": "NO",
        "updated_at": "NO",
    }


async def test_user_email_is_unique(db_session):
    db_session.add(User(email="duplicate@example.com"))
    await db_session.commit()

    db_session.add(User(email="duplicate@example.com"))

    with pytest.raises(IntegrityError):
        await db_session.commit()

    await db_session.rollback()


async def test_wishlist_user_product_is_unique(db_session):
    user = User(email=f"wishlist-{uuid4()}@example.com")
    product = Product(name="Wishlist product", attributes={})
    db_session.add_all([user, product])
    await db_session.commit()

    db_session.add(WishlistItem(user_id=user.id, product_id=product.id))
    await db_session.commit()

    db_session.add(WishlistItem(user_id=user.id, product_id=product.id))

    with pytest.raises(IntegrityError):
        await db_session.commit()

    await db_session.rollback()


async def test_search_result_session_listing_is_unique(db_session):
    session = ShoppingSession(query="unique search result")
    listing = await _build_listing(db_session)
    db_session.add(session)
    await db_session.commit()

    db_session.add(SearchResult(session_id=session.id, listing_id=listing.id))
    await db_session.commit()

    db_session.add(SearchResult(session_id=session.id, listing_id=listing.id))

    with pytest.raises(IntegrityError):
        await db_session.commit()

    await db_session.rollback()


async def test_foreign_keys_are_enforced(db_session):
    db_session.add(ShippingProfile(user_id=uuid4(), city="Nowhere"))

    with pytest.raises(IntegrityError):
        await db_session.commit()

    await db_session.rollback()


async def test_not_null_constraints_are_enforced(db_session):
    db_session.add(ShoppingSession(query=None))

    with pytest.raises(IntegrityError):
        await db_session.commit()

    await db_session.rollback()


async def test_deleting_a_user_applies_database_delete_actions(db_session):
    user = User(email=f"cascade-{uuid4()}@example.com")
    product = Product(name="Cascade product", attributes={})
    db_session.add_all([user, product])
    await db_session.commit()

    shopping_session = ShoppingSession(user_id=user.id, query="cascade me")
    db_session.add_all(
        [
            shopping_session,
            WishlistItem(user_id=user.id, product_id=product.id),
            ShippingProfile(user_id=user.id, city="Casablanca"),
        ]
    )
    await db_session.commit()

    db_session.add_all(
        [
            SearchResult(session_id=shopping_session.id),
            AgentRun(session_id=shopping_session.id, agent_name="cascade-agent"),
        ]
    )
    await db_session.commit()

    await db_session.execute(
        text("DELETE FROM users WHERE id = :user_id"),
        {"user_id": user.id},
    )
    await db_session.commit()

    assert (
        await _scalar(
            db_session,
            "SELECT count(*) FROM wishlist_items WHERE user_id = :user_id",
            user_id=user.id,
        )
        == 0
    )
    assert (
        await _scalar(
            db_session,
            "SELECT count(*) FROM shipping_profiles WHERE user_id = :user_id",
            user_id=user.id,
        )
        == 0
    )
    assert (
        await _scalar(
            db_session,
            "SELECT count(*) FROM shopping_sessions WHERE id = :session_id "
            "AND user_id IS NULL",
            session_id=shopping_session.id,
        )
        == 1
    )
    assert (
        await _scalar(
            db_session,
            "SELECT count(*) FROM search_results WHERE session_id = :session_id",
            session_id=shopping_session.id,
        )
        == 1
    )
    assert (
        await _scalar(
            db_session,
            "SELECT count(*) FROM agent_runs WHERE session_id = :session_id",
            session_id=shopping_session.id,
        )
        == 1
    )


async def test_deleting_a_session_cascades_children(db_session):
    session = ShoppingSession(query="delete children")
    db_session.add(session)
    await db_session.commit()

    db_session.add_all(
        [
            SearchResult(session_id=session.id),
            AgentRun(session_id=session.id, agent_name="child-agent"),
        ]
    )
    await db_session.commit()

    await db_session.execute(
        text("DELETE FROM shopping_sessions WHERE id = :session_id"),
        {"session_id": session.id},
    )
    await db_session.commit()

    assert (
        await _scalar(
            db_session,
            "SELECT count(*) FROM search_results WHERE session_id = :session_id",
            session_id=session.id,
        )
        == 0
    )
    assert (
        await _scalar(
            db_session,
            "SELECT count(*) FROM agent_runs WHERE session_id = :session_id",
            session_id=session.id,
        )
        == 0
    )


async def test_product_with_listings_cannot_be_deleted(db_session):
    listing = await _build_listing(db_session)

    with pytest.raises(IntegrityError):
        await db_session.execute(
            text("DELETE FROM products WHERE id = :product_id"),
            {"product_id": listing.product_id},
        )
        await db_session.commit()

    await db_session.rollback()


async def test_numeric_and_timezone_values_round_trip(db_session):
    listing = await _build_listing(db_session)
    listing_id = listing.id
    db_session.expire_all()

    stored = await db_session.get(ProductListing, listing_id)

    assert stored is not None
    assert stored.price == Decimal("1234.56")
    assert isinstance(stored.price, Decimal)
    assert stored.created_at.tzinfo is not None
    assert stored.created_at < datetime.now(UTC)
