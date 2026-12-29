from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.repositories import UserRepository
from tests.helpers import TEST_PASSWORD, register_user


async def test_register_creates_user_without_exposing_password(
    client: AsyncClient,
):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "new-user@example.com",
            "password": TEST_PASSWORD,
            "full_name": "New User",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id",
        "email",
        "full_name",
        "is_active",
        "role",
        "created_at",
        "updated_at",
    }
    assert body["email"] == "new-user@example.com"
    assert body["full_name"] == "New User"
    assert body["role"] == "user"
    assert body["is_active"] is True
    assert "password" not in body
    assert "hashed_password" not in body


async def test_register_stores_argon2id_hash(
    client: AsyncClient,
    db_session: AsyncSession,
):
    await register_user(client, "hashed@example.com")

    user = await UserRepository(db_session).get_by_email("hashed@example.com")

    assert user is not None
    assert user.hashed_password is not None
    assert user.hashed_password != TEST_PASSWORD
    assert user.hashed_password.startswith("$argon2id$")


async def test_register_rejects_duplicate_email(client: AsyncClient):
    await register_user(client, "duplicate@example.com")

    response = await client.post(
        "/api/v1/auth/register",
        json={"email": "duplicate@example.com", "password": TEST_PASSWORD},
    )

    assert response.status_code == 409


async def test_register_rejects_invalid_input(client: AsyncClient):
    invalid_email = await client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": TEST_PASSWORD},
    )
    short_password = await client.post(
        "/api/v1/auth/register",
        json={"email": "short@example.com", "password": "short"},
    )

    assert invalid_email.status_code == 422
    assert short_password.status_code == 422


async def test_login_returns_bearer_token(client: AsyncClient):
    await register_user(client, "login@example.com")

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.com", "password": TEST_PASSWORD},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]


async def test_login_rejects_wrong_password(client: AsyncClient):
    await register_user(client, "wrong-password@example.com")

    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "wrong-password@example.com",
            "password": "not-the-right-password",
        },
    )

    assert response.status_code == 401


async def test_login_rejects_unknown_email(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": TEST_PASSWORD},
    )

    assert response.status_code == 401


async def test_login_rejects_inactive_user(
    client: AsyncClient,
    db_session: AsyncSession,
):
    await register_user(client, "inactive@example.com")
    user = await UserRepository(db_session).get_by_email("inactive@example.com")
    assert user is not None
    user.is_active = False
    await db_session.commit()

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@example.com", "password": TEST_PASSWORD},
    )

    assert response.status_code == 401


async def test_login_rejects_user_without_password_hash(
    client: AsyncClient,
    db_session: AsyncSession,
):
    await register_user(client, "no-hash@example.com")
    user = await UserRepository(db_session).get_by_email("no-hash@example.com")
    assert user is not None
    user.hashed_password = None
    await db_session.commit()

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "no-hash@example.com", "password": TEST_PASSWORD},
    )

    assert response.status_code == 401


async def test_login_response_only_exposes_the_token(client: AsyncClient):
    await register_user(client, "token-shape@example.com")

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "token-shape@example.com", "password": TEST_PASSWORD},
    )

    assert response.status_code == 200
    assert set(response.json()) == {"access_token", "token_type"}
    assert TEST_PASSWORD not in response.text


async def test_user_endpoint_never_returns_password_fields(
    client: AsyncClient,
    user_a,
):
    user, headers = user_a

    response = await client.get(f"/api/v1/users/{user['id']}", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert "password" not in body
    assert "hashed_password" not in body
    assert TEST_PASSWORD not in response.text
    assert "$argon2" not in response.text


async def test_token_of_inactive_user_is_rejected(
    client: AsyncClient,
    user_a,
    db_session: AsyncSession,
):
    user, _ = user_a
    token = create_access_token(UUID(user["id"]))
    stored = await UserRepository(db_session).get_by_id(UUID(user["id"]))
    assert stored is not None
    stored.is_active = False
    await db_session.commit()

    response = await client.get(
        "/api/v1/shopping-sessions/",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"email": "missing-password@example.com"},
        {"password": TEST_PASSWORD},
        {"email": "not-an-email", "password": TEST_PASSWORD},
        {"email": "short@example.com", "password": "short"},
        {"email": "long@example.com", "password": "x" * 129},
        {
            "email": "long-name@example.com",
            "password": TEST_PASSWORD,
            "full_name": "x" * 151,
        },
        {"email": 123, "password": TEST_PASSWORD},
        {"email": "bad-password-type@example.com", "password": 123},
    ],
)
async def test_register_rejects_invalid_payloads(
    client: AsyncClient,
    payload: dict,
):
    response = await client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"]


async def test_session_status_reflects_cookie_lifecycle(
    client: AsyncClient,
    user_a,
):
    user, _ = user_a

    # Missing token/cookie returns unauthenticated 200 (no noisy 401 on bootstrap).
    anon = await client.get("/api/v1/auth/session")
    assert anon.status_code == 200
    assert anon.json() == {"authenticated": False, "user": None}

    # Login with X-Auth-Cookie sets HttpOnly cookie.
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": user["email"], "password": TEST_PASSWORD},
        headers={"X-Auth-Cookie": "1"},
    )
    assert login.status_code == 200
    assert "aisa_access_token" in login.cookies

    # Session check with cookie restores authenticated user.
    authed = await client.get("/api/v1/auth/session")
    assert authed.status_code == 200
    body = authed.json()
    assert body["authenticated"] is True
    assert body["user"]["id"] == user["id"]
    assert body["user"]["email"] == user["email"]

    # Logout clears cookie and subsequent session check is unauthenticated.
    logout = await client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    after_logout = await client.get("/api/v1/auth/session")
    assert after_logout.status_code == 200
    assert after_logout.json() == {"authenticated": False, "user": None}


async def test_session_status_rejects_invalid_cookie_without_error(
    client: AsyncClient,
):
    client.cookies.set("aisa_access_token", "invalid.jwt.token")
    res = await client.get("/api/v1/auth/session")
    assert res.status_code == 200
    assert res.json() == {"authenticated": False, "user": None}
