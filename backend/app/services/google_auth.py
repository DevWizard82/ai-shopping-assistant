import asyncio
import hmac
import json
import logging
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
import jwt
from google.auth.exceptions import TransportError
from google.oauth2 import id_token as google_id_token

from app.core.exceptions import (
    ForbiddenError,
    ServiceUnavailableError,
    UnauthorizedError,
)

logger = logging.getLogger(__name__)

GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v1/certs"
GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
_MAX_FUTURE_IAT_SECONDS = 60
_UNKNOWN_KID_RETRY_SECONDS = 30.0
_FETCH_TIMEOUT_SECONDS = 10.0
_INVALID_TOKEN_MESSAGE = "Invalid or expired Google ID token."
_UNAVAILABLE_MESSAGE = "Google Sign-In is temporarily unavailable."
_INVALID_NONCE_MESSAGE = "Invalid Google ID token nonce."
_EMAIL_UNAVAILABLE_MESSAGE = (
    "Google account email is missing or not verified."
)


class InvalidGoogleTokenError(UnauthorizedError):
    """Raised when a Google ID token cannot be accepted."""


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: str
    email_verified: bool
    name: str | None = None
    nonce: str | None = None
    token_expires_at: datetime | None = None


class _CertsResponse:
    def __init__(self, data: bytes) -> None:
        self.status = httpx.codes.OK
        self.data = data


def _default_fetch(url: str) -> tuple[int, bytes]:
    try:
        response = httpx.get(url, timeout=_FETCH_TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE) from exc
    return response.status_code, response.content


def _parse_certs(data: bytes) -> tuple[dict[str, Any], set[str]]:
    try:
        certs = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE) from exc

    if not isinstance(certs, dict):
        raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE)

    keys = certs.get("keys")
    if isinstance(keys, list):
        kids = {
            key["kid"]
            for key in keys
            if isinstance(key, dict) and isinstance(key.get("kid"), str)
        }
        return certs, kids
    if certs and all(isinstance(value, str) for value in certs.values()):
        return certs, set(certs)

    raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE)


class GoogleCertsRequest:
    """Thread-safe cached certificate fetcher for google-auth verification."""

    def __init__(
        self,
        *,
        certs_url: str = GOOGLE_CERTS_URL,
        ttl_seconds: int = 21600,
        fetcher: Callable[[str], tuple[int, bytes]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.certs_url = certs_url
        self.ttl_seconds = ttl_seconds
        self._fetcher = fetcher or _default_fetch
        self._clock = clock
        self._lock = threading.Lock()
        self._data: bytes | None = None
        self._fetched_at = 0.0
        self._unknown_kid: str | None = None
        self._unknown_kid_at = 0.0

    def _fetch_locked(self) -> None:
        status, data = self._fetcher(self.certs_url)
        if status != httpx.codes.OK:
            raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE)
        _parse_certs(data)
        self._data = data
        self._fetched_at = self._clock()
        if self._unknown_kid is not None and self._data:
            _, cached_kids = _parse_certs(self._data)
            if self._unknown_kid in cached_kids:
                self._unknown_kid = None

    def _is_expired_locked(self, now: float) -> bool:
        return self._data is None or (
            self.ttl_seconds <= 0
            or now - self._fetched_at >= self.ttl_seconds
        )

    def prepare(self, kid: str | None) -> None:
        with self._lock:
            now = self._clock()
            if self._is_expired_locked(now):
                self._fetch_locked()
                return

            if not kid or self._data is None:
                return

            _, cached_kids = _parse_certs(self._data)
            if kid in cached_kids:
                return
            if kid == self._unknown_kid and (
                now - self._unknown_kid_at < _UNKNOWN_KID_RETRY_SECONDS
            ):
                return

            self._unknown_kid = kid
            self._unknown_kid_at = now
            try:
                self._fetch_locked()
            except Exception:
                self._unknown_kid = None
                self._unknown_kid_at = 0.0
                raise

    def __call__(
        self,
        url: str,
        method: str = "GET",
        **kwargs: Any,
    ) -> _CertsResponse:
        if method != "GET":
            raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE)
        with self._lock:
            if self._is_expired_locked(self._clock()):
                self._fetch_locked()
            if self._data is None:
                raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE)
            return _CertsResponse(self._data)


class GoogleTokenVerifier:
    def __init__(
        self,
        client_ids: Sequence[str],
        *,
        certs_request: GoogleCertsRequest | None = None,
        certs_url: str = GOOGLE_CERTS_URL,
        cache_ttl_seconds: int = 21600,
        require_nonce: bool = True,
    ) -> None:
        self.client_ids = [client_id for client_id in client_ids if client_id]
        self.certs_request = certs_request or GoogleCertsRequest(
            certs_url=certs_url,
            ttl_seconds=cache_ttl_seconds,
        )
        self.require_nonce = require_nonce

    def _verify_sync(self, token: str) -> dict[str, Any]:
        claims = google_id_token.verify_oauth2_token(
            token,
            self.certs_request,
            audience=self.client_ids,
        )
        return dict(claims)

    def _validate_claims(
        self,
        claims: dict[str, Any],
        nonce: str | None,
    ) -> GoogleIdentity:
        now = time.time()

        if claims.get("iss") not in GOOGLE_ISSUERS:
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE)

        audience = claims.get("aud")
        audiences = [audience] if isinstance(audience, str) else audience
        if not isinstance(audiences, list) or not any(
            isinstance(item, str) and item in self.client_ids
            for item in audiences
        ):
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE)

        exp = claims.get("exp")
        if (
            isinstance(exp, bool)
            or not isinstance(exp, (int, float))
            or exp <= now
        ):
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE)

        iat = claims.get("iat")
        if (
            isinstance(iat, bool)
            or not isinstance(iat, (int, float))
            or iat > now + _MAX_FUTURE_IAT_SECONDS
        ):
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE)

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE)
        subject = subject.strip()
        if len(subject) > 255:
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE)

        token_nonce = claims.get("nonce")
        if (self.require_nonce or nonce is not None) and (
            not isinstance(nonce, str)
            or not nonce
            or not isinstance(token_nonce, str)
            or not hmac.compare_digest(token_nonce, nonce)
        ):
            raise InvalidGoogleTokenError(_INVALID_NONCE_MESSAGE)

        email = claims.get("email")
        if (
            not isinstance(email, str)
            or "@" not in email
            or claims.get("email_verified") is not True
        ):
            raise ForbiddenError(_EMAIL_UNAVAILABLE_MESSAGE)

        email = email.strip().lower()
        if not email or len(email) > 255:
            raise ForbiddenError(_EMAIL_UNAVAILABLE_MESSAGE)

        raw_name = claims.get("name")
        name = (
            raw_name.strip()[:150]
            if isinstance(raw_name, str) and raw_name.strip()
            else None
        )
        return GoogleIdentity(
            subject=subject,
            email=email,
            email_verified=True,
            name=name,
            nonce=token_nonce if isinstance(token_nonce, str) else None,
            token_expires_at=datetime.fromtimestamp(exp, tz=UTC),
        )

    async def verify(
        self,
        id_token: str,
        nonce: str | None = None,
    ) -> GoogleIdentity:
        if not self.client_ids:
            raise ServiceUnavailableError(
                "Google Sign-In is not configured on this server."
            )

        try:
            header = jwt.get_unverified_header(id_token)
        except jwt.InvalidTokenError as exc:
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE) from exc

        if header.get("alg") != "RS256":
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE)
        kid = header.get("kid")
        if kid is not None and not isinstance(kid, str):
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE)

        try:
            await asyncio.to_thread(self.certs_request.prepare, kid)
            claims = await asyncio.to_thread(self._verify_sync, id_token)
        except (UnauthorizedError, ForbiddenError, ServiceUnavailableError):
            raise
        except TransportError as exc:
            logger.warning(
                "Google certificate retrieval failed (%s)",
                type(exc).__name__,
            )
            raise ServiceUnavailableError(_UNAVAILABLE_MESSAGE) from exc
        except Exception as exc:
            logger.warning(
                "Google ID token verification failed (%s)",
                type(exc).__name__,
            )
            raise InvalidGoogleTokenError(_INVALID_TOKEN_MESSAGE) from exc

        return self._validate_claims(claims, nonce)
