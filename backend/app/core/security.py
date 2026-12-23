from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from argon2.low_level import Type
from jwt.exceptions import InvalidTokenError

from app.core.config import settings
from app.core.exceptions import UnauthorizedError

_password_hasher = PasswordHasher(type=Type.ID)

_ACCESS_TOKEN_TYPE = "access"
_PASSWORD_RESET_TOKEN_TYPE = "password_reset"


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, hashed_password: str | None) -> bool:
    if not hashed_password:
        return False

    try:
        return _password_hasher.verify(hashed_password, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    subject: UUID,
    expires_delta: timedelta | None = None,
    role: str = "user",
) -> str:
    now = datetime.now(UTC)
    expires_at = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.access_token_expire_minutes)
    )

    payload = {
        "sub": str(subject),
        "role": role,
        "type": _ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> UUID:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "type"]},
        )
    except InvalidTokenError as exc:
        raise UnauthorizedError("Could not validate credentials") from exc

    if payload.get("type") != _ACCESS_TOKEN_TYPE:
        raise UnauthorizedError("Could not validate credentials")

    subject = payload["sub"]

    if not isinstance(subject, str):
        raise UnauthorizedError("Could not validate credentials")

    try:
        return UUID(subject)
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Could not validate credentials") from exc


def create_password_reset_token(
    subject: UUID,
    expires_delta: timedelta | None = None,
) -> str:
    now = datetime.now(UTC)
    expires_at = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.password_reset_expire_minutes)
    )

    payload = {
        "sub": str(subject),
        "type": _PASSWORD_RESET_TOKEN_TYPE,
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def decode_password_reset_token(token: str) -> UUID:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "type"]},
        )
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid or expired password reset link") from exc

    if payload.get("type") != _PASSWORD_RESET_TOKEN_TYPE:
        raise UnauthorizedError("Invalid or expired password reset link")

    subject = payload["sub"]
    if not isinstance(subject, str):
        raise UnauthorizedError("Invalid or expired password reset link")

    try:
        return UUID(subject)
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError("Invalid or expired password reset link") from exc
