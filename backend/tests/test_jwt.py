from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import create_access_token, decode_access_token


def _encode(payload: dict) -> str:
    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def _valid_payload(**overrides) -> dict:
    payload = {
        "sub": str(uuid4()),
        "type": "access",
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    payload.update(overrides)
    return payload


def test_valid_token_round_trip():
    user_id = uuid4()

    assert decode_access_token(create_access_token(user_id)) == user_id


def test_expired_token_is_rejected():
    token = create_access_token(uuid4(), expires_delta=timedelta(seconds=-1))

    with pytest.raises(UnauthorizedError):
        decode_access_token(token)


def test_token_signed_with_another_secret_is_rejected():
    token = jwt.encode(
        _valid_payload(),
        "a-different-secret-that-is-long-enough",
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(UnauthorizedError):
        decode_access_token(token)


def test_tampered_token_is_rejected():
    token = create_access_token(uuid4())

    with pytest.raises(UnauthorizedError):
        decode_access_token(f"{token}tampered")


def test_malformed_token_is_rejected():
    with pytest.raises(UnauthorizedError):
        decode_access_token("not-a-jwt")


def test_token_without_required_claims_is_rejected():
    with pytest.raises(UnauthorizedError):
        decode_access_token(_encode({"sub": str(uuid4())}))


def test_non_access_token_type_is_rejected():
    with pytest.raises(UnauthorizedError):
        decode_access_token(_encode(_valid_payload(type="refresh")))


def test_non_uuid_subject_is_rejected():
    with pytest.raises(UnauthorizedError):
        decode_access_token(_encode(_valid_payload(sub="not-a-uuid")))


def test_non_string_subject_is_rejected():
    with pytest.raises(UnauthorizedError):
        decode_access_token(_encode(_valid_payload(sub=123)))


def test_missing_subject_is_rejected():
    payload = _valid_payload()
    payload.pop("sub")

    with pytest.raises(UnauthorizedError):
        decode_access_token(_encode(payload))
