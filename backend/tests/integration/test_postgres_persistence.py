"""Persistence and query-layer tests against PostgreSQL.

The API is exercised through httpx, then the database is read with independent
sessions to prove that commits really persisted (and that rollbacks did not).
"""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import NotFoundError
from app.models import (
    AgentRun,
    SearchResult,
    ShoppingSession,
    User,
    WishlistItem,
)
from app.repositories import AgentRunRepository, SearchResultRepository
from app.services import ShippingProfileService, ShoppingSessionService, WishlistService
from tests.helpers import (
    TEST_PASSWORD,
    create_product,
    login_user,
    register_user,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

SESSION_PATH = "/api/v1/shopping-sessions/"


async def _create_session(
    client: AsyncClient,
    headers: dict[str, str],
    query: str = "running shoes",
) -> dict:
    response = await client.post(
        SESSION_PATH,
        json={"query": query},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _count(session: AsyncSession, model) -> int:
    return (await session.execute(select(func.count()).select_from(model))).scalar_one()


async def test_registration_persists_an_argon2id_hash(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
):
    await register_user(client, "persisted@example.com")

    async with session_factory() as session:
        user = (
            await session.execute(
                select(User).where(User.email == "persisted@example.com")
            )
        ).scalar_one()

    assert user.hashed_password is not None
    assert user.hashed_password.startswith("$argon2id$")
    assert user.hashed_password != TEST_PASSWORD
    assert TEST_PASSWORD not in user.hashed_password


async def test_login_uses_the_persisted_hash(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
):
    await register_user(client, "login-persisted@example.com")

    headers = await login_user(client, "login-persisted@example.com")

    response = await client.get(SESSION_PATH, headers=headers)
    assert response.status_code == 200

    async with session_factory() as session:
        assert await _count(session, User) == 1


async def test_duplicate_registration_does_not_create_a_second_row(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
):
    await register_user(client, "duplicate-pg@example.com")

    duplicate = await client.post(
        "/api/v1/auth/register",
        json={"email": "duplicate-pg@example.com", "password": TEST_PASSWORD},
    )

    assert duplicate.status_code == 409

    async with session_factory() as session:
        assert await _count(session, User) == 1

    # The failed transaction was rolled back: login still works afterwards.
    assert await login_user(client, "duplicate-pg@example.com")


async def test_email_lookup_is_case_insensitive(client: AsyncClient):
    await register_user(client, "Case-Sensitive@Example.com")

    headers = await login_user(client, "case-sensitive@example.com")
    assert headers["Authorization"].startswith("Bearer ")

    duplicate = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "CASE-SENSITIVE@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert duplicate.status_code == 409


async def test_deleted_user_is_removed_and_its_token_is_rejected(
    client: AsyncClient,
    user_a,
    session_factory: async_sessionmaker[AsyncSession],
):
    user, headers = user_a

    assert (
        await client.delete(f"/api/v1/users/{user['id']}", headers=headers)
    ).status_code == 204

    async with session_factory() as session:
        assert await session.get(User, UUID(user["id"])) is None

    assert (await client.get(SESSION_PATH, headers=headers)).status_code == 401


async def test_deleting_a_session_removes_its_children(
    client: AsyncClient,
    user_a,
    session_factory: async_sessionmaker[AsyncSession],
):
    _, headers = user_a
    session = await _create_session(client, headers)

    search_result = await client.post(
        "/api/v1/search-results/",
        json={"session_id": session["id"], "rank": 1},
        headers=headers,
    )
    agent_run = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session["id"], "agent_name": "persisted-agent"},
        headers=headers,
    )
    assert search_result.status_code == 201
    assert agent_run.status_code == 201

    assert (
        await client.delete(f"{SESSION_PATH}{session['id']}", headers=headers)
    ).status_code == 204

    async with session_factory() as db:
        assert await _count(db, SearchResult) == 0
        assert await _count(db, AgentRun) == 0
        assert await _count(db, ShoppingSession) == 0


async def test_wishlist_conflict_rolls_back_and_the_session_stays_usable(
    client: AsyncClient,
    user_a,
    curator_headers,
    session_factory: async_sessionmaker[AsyncSession],
):
    _, headers = user_a
    first_product = await create_product(
        client, name="First product", headers=curator_headers
    )
    second_product = await create_product(
        client, name="Second product", headers=curator_headers
    )

    first = await client.post(
        "/api/v1/wishlist/",
        json={"product_id": first_product["id"]},
        headers=headers,
    )
    duplicate = await client.post(
        "/api/v1/wishlist/",
        json={"product_id": first_product["id"]},
        headers=headers,
    )
    second = await client.post(
        "/api/v1/wishlist/",
        json={"product_id": second_product["id"]},
        headers=headers,
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert second.status_code == 201

    async with session_factory() as db:
        assert await _count(db, WishlistItem) == 2


async def test_duplicate_search_result_returns_conflict(
    client: AsyncClient,
    user_a,
    curator_headers,
):
    _, headers = user_a
    session = await _create_session(client, headers)
    product = await create_product(
        client, name="Search result product", headers=curator_headers
    )
    retailer = await client.post(
        "/api/v1/retailers/",
        json={"name": f"search-retailer-{uuid4()}"},
        headers=curator_headers,
    )
    listing = await client.post(
        "/api/v1/listings/",
        json={
            "product_id": product["id"],
            "retailer_id": retailer.json()["id"],
            "title": "Search result listing",
            "url": "https://example.com/search-result",
            "price": "10.00",
        },
        headers=curator_headers,
    )
    assert retailer.status_code == 201
    assert listing.status_code == 201

    payload = {
        "session_id": session["id"],
        "listing_id": listing.json()["id"],
        "rank": 1,
    }

    first = await client.post("/api/v1/search-results/", json=payload, headers=headers)
    duplicate = await client.post(
        "/api/v1/search-results/",
        json=payload,
        headers=headers,
    )
    next_result = await client.post(
        "/api/v1/search-results/",
        json={"session_id": session["id"], "rank": 2},
        headers=headers,
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert next_result.status_code == 201


async def test_repository_queries_enforce_ownership(
    client: AsyncClient,
    user_a,
    user_b,
    session_factory: async_sessionmaker[AsyncSession],
):
    user, a_headers = user_a
    other_user, _ = user_b
    session = await _create_session(client, a_headers)

    search_result = await client.post(
        "/api/v1/search-results/",
        json={"session_id": session["id"], "rank": 1},
        headers=a_headers,
    )
    agent_run = await client.post(
        "/api/v1/agent-runs/",
        json={"session_id": session["id"], "agent_name": "owned-agent"},
        headers=a_headers,
    )
    assert search_result.status_code == 201
    assert agent_run.status_code == 201

    owner_id = UUID(user["id"])
    stranger_id = UUID(other_user["id"])

    async with session_factory() as db:
        search_results = SearchResultRepository(db)
        agent_runs = AgentRunRepository(db)

        assert (
            await search_results.get_by_id(
                UUID(search_result.json()["id"]),
                owner_id,
            )
            is not None
        )
        assert (
            await search_results.get_by_id(
                UUID(search_result.json()["id"]),
                stranger_id,
            )
            is None
        )
        assert (
            await agent_runs.get_by_id(
                UUID(agent_run.json()["id"]),
                owner_id,
            )
            is not None
        )
        assert (
            await agent_runs.get_by_id(
                UUID(agent_run.json()["id"]),
                stranger_id,
            )
            is None
        )


async def test_service_layer_enforces_ownership(
    client: AsyncClient,
    user_a,
    user_b,
    product,
    session_factory: async_sessionmaker[AsyncSession],
):
    user, a_headers = user_a
    other_user, _ = user_b
    session = await _create_session(client, a_headers)
    profile = await client.post(
        "/api/v1/shipping-profiles/",
        json={"city": "Casablanca"},
        headers=a_headers,
    )
    wishlist_item = await client.post(
        "/api/v1/wishlist/",
        json={"product_id": product["id"]},
        headers=a_headers,
    )
    assert profile.status_code == 201
    assert wishlist_item.status_code == 201

    owner_id = UUID(user["id"])
    stranger_id = UUID(other_user["id"])

    async with session_factory() as db:
        sessions = ShoppingSessionService(db)
        profiles = ShippingProfileService(db)
        wishlists = WishlistService(db)

        assert await sessions.get_session(UUID(session["id"]), owner_id)
        with pytest.raises(NotFoundError):
            await sessions.get_session(UUID(session["id"]), stranger_id)

        assert (
            await profiles.get_profile(UUID(profile.json()["id"]), owner_id)
        ) is not None
        with pytest.raises(NotFoundError):
            await profiles.get_profile(UUID(profile.json()["id"]), stranger_id)

        assert (
            await wishlists.get_wishlist_item(
                UUID(wishlist_item.json()["id"]),
                owner_id,
            )
        ) is not None
        with pytest.raises(NotFoundError):
            await wishlists.get_wishlist_item(
                UUID(wishlist_item.json()["id"]),
                stranger_id,
            )


async def test_pagination_is_applied_by_the_database(
    client: AsyncClient,
    user_a,
    session_factory: async_sessionmaker[AsyncSession],
):
    _, headers = user_a
    for index in range(3):
        await _create_session(client, headers, query=f"pagination {index}")

    first_page = await client.get(
        SESSION_PATH,
        params={"limit": 2},
        headers=headers,
    )
    second_page = await client.get(
        SESSION_PATH,
        params={"skip": 2, "limit": 2},
        headers=headers,
    )

    assert first_page.status_code == 200
    assert len(first_page.json()) == 2
    assert len(second_page.json()) == 1

    async with session_factory() as db:
        assert await _count(db, ShoppingSession) == 3

    for invalid in ({"limit": 0}, {"limit": 101}, {"skip": -1}):
        response = await client.get(
            SESSION_PATH,
            params=invalid,
            headers=headers,
        )
        assert response.status_code == 422


async def test_json_and_numeric_columns_round_trip(
    client: AsyncClient,
    user_a,
    session_factory: async_sessionmaker[AsyncSession],
):
    _, headers = user_a

    created = await client.post(
        SESSION_PATH,
        json={
            "query": "typed columns",
            "budget_min": "10.50",
            "budget_max": "99.99",
            "preferences": {"color": "red", "sizes": ["M", "L"]},
        },
        headers=headers,
    )
    assert created.status_code == 201

    async with session_factory() as db:
        stored = await db.get(ShoppingSession, UUID(created.json()["id"]))

    assert stored is not None
    assert stored.budget_min == Decimal("10.50")
    assert stored.budget_max == Decimal("99.99")
    assert stored.preferences == {"color": "red", "sizes": ["M", "L"]}


async def test_requests_do_not_leave_idle_transactions(
    client: AsyncClient,
    user_a,
    engine,
):
    _, headers = user_a
    session = await _create_session(client, headers)
    await client.get(f"{SESSION_PATH}{session['id']}", headers=headers)

    async with engine.connect() as connection:
        leaked = (
            await connection.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND state = 'idle in transaction'"
                )
            )
        ).scalar_one()

    assert leaked == 0
