import hashlib
import hmac
import secrets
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
_PASSWORD_RESET_VERIFICATION_TOKEN_TYPE = "password_reset_verified"
_OTP_DIGITS = 6


def generate_otp() -> str:
    """Generate a cryptographically secure zero-padded numeric OTP."""
    return f"{secrets.randbelow(10**_OTP_DIGITS):0{_OTP_DIGITS}d}"


def hash_otp(user_id: UUID, otp: str) -> str:
    """Keyed hash so a leaked database row cannot be brute-forced offline."""
    message = f"{user_id}:{otp}".encode()
    return hmac.new(
        settings.jwt_secret_key.encode(),
        message,
        hashlib.sha256,
    ).hexdigest()


def verify_otp_hash(user_id: UUID, otp: str, otp_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(user_id, otp), otp_hash)


def hash_requester_ip(
    ip_address: str,
    *,
    purpose: str = "password-reset-ip",
) -> str:
    return hmac.new(
        settings.jwt_secret_key.encode(),
        f"{purpose}:{ip_address}".encode(),
        hashlib.sha256,
    ).hexdigest()


def hash_oidc_nonce(provider: str, nonce: str) -> str:
    """Keyed digest so consumed OIDC nonces are never stored in plaintext."""
    return hmac.new(
        settings.jwt_secret_key.encode(),
        f"oidc-nonce:{provider}:{nonce}".encode(),
        hashlib.sha256,
    ).hexdigest()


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


def create_password_reset_verification_token(
    subject: UUID,
    otp_id: UUID,
    expires_at: datetime,
) -> str:
    now = datetime.now(UTC)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)

    payload = {
        "sub": str(subject),
        "otp_id": str(otp_id),
        "type": _PASSWORD_RESET_VERIFICATION_TOKEN_TYPE,
        "iat": now,
        "exp": expires_at,
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def decode_password_reset_verification_token(token: str) -> tuple[UUID, UUID]:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "otp_id", "exp", "type"]},
        )
    except InvalidTokenError as exc:
        raise UnauthorizedError(
            "Invalid or expired password reset session"
        ) from exc

    if payload.get("type") != _PASSWORD_RESET_VERIFICATION_TOKEN_TYPE:
        raise UnauthorizedError("Invalid or expired password reset session")

    subject = payload["sub"]
    otp_id = payload["otp_id"]
    if not isinstance(subject, str) or not isinstance(otp_id, str):
        raise UnauthorizedError("Invalid or expired password reset session")

    try:
        return UUID(subject), UUID(otp_id)
    except (TypeError, ValueError) as exc:
        raise UnauthorizedError(
            "Invalid or expired password reset session"
        ) from exc
