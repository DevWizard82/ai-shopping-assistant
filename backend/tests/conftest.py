import os
from uuid import uuid4

# Force the test process onto an isolated in-memory database and a throwaway
# signing key before the application imports its settings.
os.environ["JWT_SECRET_KEY"] = "test-secret-key-that-is-at-least-32-chars"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["ENVIRONMENT"] = "test"
os.environ["AGENT_ENABLED"] = "false"
os.environ["SMTP_HOST"] = ""

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_session_factory
from app.cache.service import NullCache
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.repositories import UserRepository
from tests.helpers import (
    TEST_PASSWORD,
    create_product,
    register_and_login,
)


@pytest.fixture
async def engine() -> AsyncGenerator:
    test_engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    async with test_engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield test_engine

    await test_engine.dispose()


@pytest.fixture
async def session_factory(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


@pytest.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession]:
    async with session_factory() as session:
        yield session


@pytest.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncClient]:
    async def override_get_db() -> AsyncGenerator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    # ASGITransport does not run the lifespan, so provide the cache it would set.
    app.state.cache = NullCache()

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def user_factory(client: AsyncClient):
    async def make(
        email: str,
        password: str = TEST_PASSWORD,
    ) -> tuple[dict, dict[str, str]]:
        return await register_and_login(client, email, password)

    return make


@pytest.fixture
async def admin_user(
    client: AsyncClient,
    db_session: AsyncSession,
) -> tuple[dict, dict[str, str]]:
    email = "admin@example.com"
    user_payload, _ = await register_and_login(client, email)
    user = await UserRepository(db_session).get_by_email(email)
    assert user is not None
    user.role = "admin"
    await db_session.commit()
    user_payload["role"] = "admin"
    from tests.helpers import login_user

    headers = await login_user(client, email)
    return user_payload, headers


@pytest.fixture
async def admin_headers(admin_user) -> dict[str, str]:
    _, headers = admin_user
    return headers


@pytest.fixture
async def user_a(user_factory) -> tuple[dict, dict[str, str]]:
    return await user_factory("user-a@example.com")


@pytest.fixture
async def user_b(user_factory) -> tuple[dict, dict[str, str]]:
    return await user_factory("user-b@example.com")


@pytest.fixture
async def product(client: AsyncClient, curator_headers) -> dict:
    return await create_product(client, headers=curator_headers)


@pytest.fixture
async def curator_headers(client, db_session) -> dict[str, str]:
    email = f"curator-{uuid4()}@example.com"
    _, headers = await register_and_login(client, email)
    user = await UserRepository(db_session).get_by_email(email)
    user.role = "curator"
    await db_session.commit()
    return headers
