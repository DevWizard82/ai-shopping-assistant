from datetime import timedelta
from urllib.parse import parse_qs, urlparse
from uuid import UUID

from httpx import AsyncClient

from app.core.config import settings
from app.core.security import create_access_token, create_password_reset_token
from app.services.email import build_password_reset_message
from tests.helpers import TEST_PASSWORD, login_user, register_user


async def test_forgot_password_succeeds_for_unknown_email_without_enumeration(
    client: AsyncClient,
):
    res = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "does-not-exist@example.com"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["expires_in_minutes"] == settings.password_reset_expire_minutes
    assert body["dev_reset_url"] is None


async def test_forgot_and_reset_password_end_to_end(client: AsyncClient):
    user = await register_user(client, "reset-me@example.com", password=TEST_PASSWORD)

    forgot = await client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "reset-me@example.com"},
    )
    assert forgot.status_code == 200
    payload = forgot.json()
    assert payload["dev_reset_url"] is not None

    parsed = urlparse(payload["dev_reset_url"])
    token = parse_qs(parsed.query)["token"][0]

    # Password reset token cannot be used as a Bearer access token
    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 401

    # Regular access token cannot be used on reset-password
    access = create_access_token(UUID(user["id"]))
    wrong_type = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": access, "new_password": "NewStrongPassword9!"},
    )
    assert wrong_type.status_code == 401

    # Valid reset updates password
    reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "NewStrongPassword9!"},
    )
    assert reset.status_code == 200

    # Old password fails
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "reset-me@example.com", "password": TEST_PASSWORD},
    )
    assert old_login.status_code == 401

    # New password works
    headers = await login_user(
        client, "reset-me@example.com", password="NewStrongPassword9!"
    )
    assert headers["Authorization"].startswith("Bearer ")


async def test_expired_reset_token_is_rejected(client: AsyncClient):
    user = await register_user(client, "expired-reset@example.com")
    expired = create_password_reset_token(
        UUID(user["id"]),
        expires_delta=timedelta(seconds=-1),
    )

    res = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": expired, "new_password": "NewStrongPassword9!"},
    )
    assert res.status_code == 401


def test_build_password_reset_message_contains_plain_and_html():
    msg = build_password_reset_message(
        to_email="salma@shopai.ma",
        reset_url="http://localhost:8081/reset-password?token=abc",
        expires_minutes=30,
    )
    assert msg["To"] == "salma@shopai.ma"
    assert "Reset your ShopAI password" in msg["Subject"]
    body = msg.as_string()
    assert "http://localhost:8081/reset-password?token=abc" in body
    assert "30 minutes" in body
