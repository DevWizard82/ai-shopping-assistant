"""Token edge cases exercised through the HTTP API.

The decoding units are covered in ``test_jwt.py``; these tests verify that the
same failures surface as ``401`` responses from a protected route instead of
leaking as ``500`` errors.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from httpx import AsyncClient

from app.core.config import settings

PROTECTED_PATH = "/api/v1/shopping-sessions/"


def _encode(payload: dict, secret: str | None = None) -> str:
    return jwt.encode(
        payload,
        secret or settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def _payload(**overrides) -> dict:
    now = datetime.now(UTC)
    payload = {
        "sub": str(uuid4()),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    payload.update(overrides)
    return payload


async def _assert_unauthorized(
    client: AsyncClient,
    authorization: str | None,
) -> None:
    headers = {} if authorization is None else {"Authorization": authorization}

    response = await client.get(PROTECTED_PATH, headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_missing_authorization_header_is_rejected(client: AsyncClient):
    await _assert_unauthorized(client, None)


@pytest.mark.parametrize(
    "authorization",
    [
        "",
        "Bearer",
        "Bearer ",
        "Basic dXNlcjpwYXNzd29yZA==",
        "Token some-token",
    ],
)
async def test_missing_or_malformed_bearer_header_is_rejected(
    client: AsyncClient,
    authorization: str,
):
    await _assert_unauthorized(client, authorization)


@pytest.mark.parametrize(
    "token",
    [
        "not-a-jwt",
        "a.b.c",
        "eyJhbGciOiJIUzI1NiJ9.e30.invalid-signature",
    ],
)
async def test_malformed_token_is_rejected(client: AsyncClient, token: str):
    await _assert_unauthorized(client, f"Bearer {token}")


async def test_token_with_invalid_signature_is_rejected(client: AsyncClient):
    token = _encode(
        _payload(),
        secret="a-different-secret-that-is-long-enough",
    )

    await _assert_unauthorized(client, f"Bearer {token}")


async def test_expired_token_is_rejected(client: AsyncClient):
    token = _encode(
        _payload(exp=datetime.now(UTC) - timedelta(seconds=1)),
    )

    await _assert_unauthorized(client, f"Bearer {token}")


async def test_non_access_token_type_is_rejected(client: AsyncClient):
    token = _encode(_payload(type="refresh"))

    await _assert_unauthorized(client, f"Bearer {token}")


async def test_token_without_type_claim_is_rejected(client: AsyncClient):
    payload = _payload()
    payload.pop("type")

    await _assert_unauthorized(client, f"Bearer {_encode(payload)}")


async def test_token_without_subject_claim_is_rejected(client: AsyncClient):
    payload = _payload()
    payload.pop("sub")

    await _assert_unauthorized(client, f"Bearer {_encode(payload)}")


async def test_token_with_invalid_uuid_subject_is_rejected(client: AsyncClient):
    token = _encode(_payload(sub="not-a-uuid"))

    await _assert_unauthorized(client, f"Bearer {token}")


async def test_token_with_non_string_subject_is_rejected(client: AsyncClient):
    token = _encode(_payload(sub=123))

    await _assert_unauthorized(client, f"Bearer {token}")


async def test_token_for_unknown_user_is_rejected(client: AsyncClient):
    token = _encode(_payload(sub=str(uuid4())))

    await _assert_unauthorized(client, f"Bearer {token}")
