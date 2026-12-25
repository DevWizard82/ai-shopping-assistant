"""PostgreSQL integration-test fixtures.

These tests run against a real PostgreSQL database configured through
``TEST_DATABASE_URL``. They never fall back to SQLite: when the variable is
missing they are skipped, and the URL is refused unless its database name ends
in ``_test`` (so destructive cleanup can never hit the development database).
"""

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.api.dependencies import get_session_factory
from app.cache.service import NullCache
from app.db.session import get_db
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[2]
TEST_DATABASE_URL_ENV = "TEST_DATABASE_URL"
_TEST_DATABASE_SUFFIX = "_test"


def _require_test_database_url(mark_expression: str) -> URL:
    raw_url = os.environ.get(TEST_DATABASE_URL_ENV)

    if not raw_url:
        message = (
            f"{TEST_DATABASE_URL_ENV} is not set; "
            "PostgreSQL integration tests were not run."
        )
        if "integration" in mark_expression or "postgres" in mark_expression:
            pytest.fail(message)
        pytest.skip(message)

    url = make_url(raw_url)

    if url.get_backend_name() != "postgresql":
        pytest.fail(
            f"{TEST_DATABASE_URL_ENV} must be a PostgreSQL URL, got {url.drivername!r}."
        )

    if not (url.database or "").endswith(_TEST_DATABASE_SUFFIX):
        pytest.fail(
            f"Refusing to run destructive tests against {url.database!r}: "
            f"the database name must end in {_TEST_DATABASE_SUFFIX!r}."
        )

    return url


@pytest.fixture(scope="session")
def postgres_database_url(request: pytest.FixtureRequest) -> URL:
    mark_expression = getattr(request.config.option, "markexpr", "") or ""
    return _require_test_database_url(mark_expression)


async def _reset_public_schema(url: URL) -> None:
    engine = create_async_engine(url)

    try:
        async with engine.begin() as connection:
            await connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            await connection.execute(text("CREATE SCHEMA public"))
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def migrated_database(postgres_database_url: URL) -> URL:
    """Rebuild the test database from the current migration head.

    The test database is disposable, so its ``public`` schema is recreated and
    ``alembic upgrade head`` is run once per session. This verifies the real
    migration path instead of ``metadata.create_all``.
    """

    asyncio.run(_reset_public_schema(postgres_database_url))

    environment = os.environ.copy()
    environment["DATABASE_URL"] = postgres_database_url.render_as_string(
        hide_password=False
    )

    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    if completed.returncode != 0:
        pytest.fail(
            "alembic upgrade head failed against the test database:\n"
            f"{completed.stdout}\n{completed.stderr}"
        )

    return postgres_database_url


@pytest.fixture
async def engine(migrated_database: URL):
    test_engine = create_async_engine(migrated_database)

    yield test_engine

    await test_engine.dispose()


async def _truncate_application_tables(engine) -> None:
    async with engine.begin() as connection:
        table_names = (
            (
                await connection.execute(
                    text(
                        "SELECT tablename FROM pg_tables "
                        "WHERE schemaname = 'public' "
                        "AND tablename <> 'alembic_version'"
                    )
                )
            )
            .scalars()
            .all()
        )

        if table_names:
            identifiers = ", ".join(f'"{name}"' for name in table_names)
            await connection.execute(
                text(f"TRUNCATE TABLE {identifiers} RESTART IDENTITY CASCADE")
            )


@pytest.fixture(autouse=True)
async def clean_database(engine) -> AsyncGenerator[None]:
    """Start every test from an empty database, regardless of earlier runs."""

    await _truncate_application_tables(engine)

    yield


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
    session = session_factory()

    try:
        yield session
    finally:
        await session.rollback()
        await session.close()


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

    try:
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
