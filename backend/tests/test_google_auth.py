import base64
import json
import time
from datetime import timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_google_verifier
from app.core.exceptions import (
    ForbiddenError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.security import decode_access_token
from app.main import app
from app.models import ExternalIdentity, User
from app.services.google_auth import (
    GoogleCertsRequest,
    GoogleTokenVerifier,
    InvalidGoogleTokenError,
)
from tests.helpers import TEST_PASSWORD, login_user, register_user

GOOGLE_URL = "/api/v1/auth/google"
CLIENT_ID = "test-web-client.apps.googleusercontent.com"
OTHER_CLIENT_ID = "other-web-client.apps.googleusercontent.com"
KID = "test-key-1"
OTHER_KID = "test-key-2"
NONCE = "nonce-12345678"


def _b64uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _make_key(kid: str):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64uint(numbers.n),
        "e": _b64uint(numbers.e),
    }
    return private_key, jwk


@pytest.fixture(scope="module")
def keys():
    first_private, first_jwk = _make_key(KID)
    second_private, second_jwk = _make_key(OTHER_KID)
    return {
        KID: (first_private, first_jwk),
        OTHER_KID: (second_private, second_jwk),
    }


def _payload(**overrides):
    now = int(time.time())
    payload = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "google-subject-123",
        "email": "google.user@example.com",
        "email_verified": True,
        "name": "Google User",
        "iat": now,
        "exp": now + 3600,
        "nonce": NONCE,
    }
    for key, value in overrides.items():
        if value is None:
            payload.pop(key, None)
        else:
            payload[key] = value
    return payload


def _token(keys, *, kid: str = KID, signing_kid: str | None = None, **overrides):
    signing_key = keys[signing_kid or kid][0]
    return jwt.encode(
        _payload(**overrides),
        signing_key,
        algorithm="RS256",
        headers={"kid": kid},
    )


class FakeFetcher:
    def __init__(
        self,
        keys,
        *,
        status: int = 200,
        body: bytes | None = None,
        bodies: list[dict] | None = None,
    ):
        self.keys = keys
        self.status = status
        self.body = body
        self.bodies = bodies
        self.calls = 0

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.calls += 1
        if self.body is not None:
            return self.status, self.body
        if self.bodies:
            jwks = self.bodies[min(self.calls - 1, len(self.bodies) - 1)]
        else:
            jwks = {"keys": [value[1] for value in self.keys.values()]}
        return self.status, json.dumps(jwks).encode()


def _verifier(
    keys,
    *,
    client_ids=(CLIENT_ID,),
    require_nonce: bool = True,
    fetcher: FakeFetcher | None = None,
    ttl_seconds: int = 3600,
    clock=None,
):
    fetcher = fetcher or FakeFetcher(keys)
    kwargs = {}
    if clock is not None:
        kwargs["clock"] = clock
    certs_request = GoogleCertsRequest(
        certs_url="https://test/certs",
        ttl_seconds=ttl_seconds,
        fetcher=fetcher,
        **kwargs,
    )
    verifier = GoogleTokenVerifier(
        list(client_ids),
        certs_request=certs_request,
        require_nonce=require_nonce,
    )
    return verifier, fetcher


@pytest.fixture
def google_override():
    def apply(verifier: GoogleTokenVerifier) -> None:
        app.dependency_overrides[get_google_verifier] = lambda: verifier

    return apply


async def test_verify_returns_normalized_identity(keys):
    verifier, _ = _verifier(keys)
    token = _token(keys, email="Mixed.Case@Example.COM", name="  Ada  ")

    identity = await verifier.verify(token, NONCE)

    assert identity.subject == "google-subject-123"
    assert identity.email == "mixed.case@example.com"
    assert identity.email_verified is True
    assert identity.name == "Ada"


async def test_verify_accepts_configured_audience_list(keys):
    verifier, _ = _verifier(keys, client_ids=(OTHER_CLIENT_ID, CLIENT_ID))

    identity = await verifier.verify(_token(keys, aud=CLIENT_ID), NONCE)

    assert identity.subject == "google-subject-123"


async def test_verify_rejects_bad_signature(keys):
    verifier, _ = _verifier(keys)
    token = _token(keys, kid=KID, signing_kid=OTHER_KID)

    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(token, NONCE)


@pytest.mark.parametrize(
    "overrides",
    [
        {"iss": "https://evil.example"},
        {"aud": "unexpected-client.apps.googleusercontent.com"},
    ],
)
async def test_verify_rejects_wrong_issuer_or_audience(keys, overrides):
    verifier, _ = _verifier(keys)

    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(_token(keys, **overrides), NONCE)


async def test_verify_rejects_expired_token(keys):
    verifier, _ = _verifier(keys)
    token = _token(keys, exp=int(time.time()) - 5)

    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(token, NONCE)


async def test_verify_rejects_missing_or_future_iat(keys):
    verifier, _ = _verifier(keys)

    for overrides in (
        {"iat": None},
        {"iat": int(time.time()) + 3600},
    ):
        with pytest.raises(InvalidGoogleTokenError):
            await verifier.verify(_token(keys, **overrides), NONCE)


async def test_verify_rejects_nonce_mismatch_or_missing(keys):
    verifier, _ = _verifier(keys)
    token = _token(keys, nonce=NONCE)

    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(token, "different-nonce-1")
    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(token, None)
    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(_token(keys, nonce=None), NONCE)
    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(_token(keys, nonce="different-nonce-1"), NONCE)


async def test_verify_allows_absent_nonce_when_configured_off(keys):
    verifier, _ = _verifier(keys, require_nonce=False)
    token = _token(keys, nonce=None)

    identity = await verifier.verify(token, None)

    assert identity.subject == "google-subject-123"


async def test_verify_rejects_missing_or_blank_subject(keys):
    verifier, _ = _verifier(keys)

    for overrides in ({"sub": None}, {"sub": "   "}):
        with pytest.raises(InvalidGoogleTokenError):
            await verifier.verify(_token(keys, **overrides), NONCE)


@pytest.mark.parametrize(
    "overrides",
    [
        {"email_verified": False},
        {"email_verified": "true"},
        {"email": None},
        {"email": "no-at-sign"},
    ],
)
async def test_verify_rejects_unverified_or_missing_email(keys, overrides):
    verifier, _ = _verifier(keys)

    with pytest.raises(ForbiddenError):
        await verifier.verify(_token(keys, **overrides), NONCE)


@pytest.mark.parametrize(
    "token_value",
    [
        "not-a-jwt",
        "ya29." + "a" * 60,
        jwt.encode(
            _payload(),
            "test-secret-key-that-is-at-least-32-chars",
            algorithm="HS256",
        ),
    ],
)
async def test_verify_rejects_malformed_or_non_rs256_tokens(keys, token_value):
    verifier, _ = _verifier(keys)

    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(token_value, NONCE)


async def test_verify_rejects_access_token_jwt_shape(keys):
    verifier, _ = _verifier(keys)
    token = _token(
        keys,
        aud="https://www.googleapis.com/oauth2/v3/userinfo",
        iss="https://accounts.google.com",
    )

    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(token, NONCE)


async def test_verify_requires_configured_client_ids(keys):
    verifier, fetcher = _verifier(keys, client_ids=())

    with pytest.raises(ServiceUnavailableError):
        await verifier.verify(_token(keys), NONCE)
    assert fetcher.calls == 0


async def test_certs_cache_ttl_and_rotation(keys):
    now = [1000.0]
    only_first = {"keys": [keys[KID][1]]}
    both_keys = {"keys": [keys[KID][1], keys[OTHER_KID][1]]}
    fetcher = FakeFetcher(keys, bodies=[both_keys])
    verifier, _ = _verifier(
        keys,
        fetcher=fetcher,
        ttl_seconds=60,
        clock=lambda: now[0],
    )

    await verifier.verify(_token(keys), NONCE)
    await verifier.verify(_token(keys), NONCE)
    assert fetcher.calls == 1

    now[0] = 1061.0
    await verifier.verify(_token(keys), NONCE)
    assert fetcher.calls == 2

    now[0] = 1062.0
    await verifier.verify(_token(keys, kid=OTHER_KID), NONCE)
    assert fetcher.calls == 2

    rotation_fetcher = FakeFetcher(keys, bodies=[only_first, both_keys])
    rotated, _ = _verifier(keys, fetcher=rotation_fetcher)
    await rotated.verify(_token(keys), NONCE)
    assert rotation_fetcher.calls == 1
    identity = await rotated.verify(_token(keys, kid=OTHER_KID), NONCE)
    assert identity.subject == "google-subject-123"
    assert rotation_fetcher.calls == 2


async def test_unknown_kid_forces_one_refresh_and_is_throttled(keys):
    now = [1000.0]
    fetcher = FakeFetcher(keys)
    verifier, _ = _verifier(
        keys,
        fetcher=fetcher,
        ttl_seconds=3600,
        clock=lambda: now[0],
    )
    unknown = "unknown-kid"
    token = _token(keys, kid=KID)

    await verifier.verify(token, NONCE)
    assert fetcher.calls == 1

    claims = jwt.decode(
        token,
        options={"verify_signature": False},
        algorithms=["RS256"],
    )
    unknown_token = jwt.encode(
        claims,
        keys[KID][0],
        algorithm="RS256",
        headers={"kid": unknown},
    )
    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(unknown_token, NONCE)
    assert fetcher.calls == 2

    with pytest.raises(InvalidGoogleTokenError):
        await verifier.verify(unknown_token, NONCE)
    assert fetcher.calls == 2


async def test_certs_fetch_failure_is_unavailable(keys):
    verifier, _ = _verifier(
        keys,
        fetcher=FakeFetcher(keys, status=500, body=b"{}"),
    )
    with pytest.raises(ServiceUnavailableError):
        await verifier.verify(_token(keys), NONCE)

    malformed, _ = _verifier(
        keys,
        fetcher=FakeFetcher(keys, status=200, body=b"not-json"),
    )
    with pytest.raises(ServiceUnavailableError):
        await malformed.verify(_token(keys), NONCE)


async def test_google_endpoint_first_login_creates_user_and_identity(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)

    response = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="nonce-disabled-2"),
            "nonce": "nonce-disabled-2",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    user_id = decode_access_token(body["access_token"])

    user = await db_session.get(User, user_id)
    assert user is not None
    assert user.email == "google.user@example.com"
    assert user.full_name == "Google User"
    assert user.role == "user"
    assert user.is_active is True
    assert user.hashed_password is None

    identities = list(
        (
            await db_session.execute(
                select(ExternalIdentity).where(
                    ExternalIdentity.user_id == user_id
                )
            )
        ).scalars()
    )
    assert len(identities) == 1
    identity = identities[0]
    assert identity.provider == "google"
    assert identity.subject == "google-subject-123"
    assert identity.email == "google.user@example.com"
    assert identity.email_verified is True

    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "google.user@example.com"


async def test_google_endpoint_repeat_login_reuses_identity(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)

    first = await client.post(
        GOOGLE_URL,
        json={"id_token": _token(keys, nonce="nonce-repeat-1"), "nonce": "nonce-repeat-1"},
    )
    second = await client.post(
        GOOGLE_URL,
        json={"id_token": _token(keys, nonce="nonce-repeat-2"), "nonce": "nonce-repeat-2"},
    )

    assert first.status_code == 200
    assert second.status_code == 200
    first_id = decode_access_token(first.json()["access_token"])
    second_id = decode_access_token(second.json()["access_token"])
    assert first_id == second_id

    user_count = (
        await db_session.execute(select(func.count()).select_from(User))
    ).scalar_one()
    identity_count = (
        await db_session.execute(
            select(func.count()).select_from(ExternalIdentity)
        )
    ).scalar_one()
    assert user_count == 1
    assert identity_count == 1


async def test_google_endpoint_updates_email_for_existing_identity(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)
    first = await client.post(
        GOOGLE_URL,
        json={"id_token": _token(keys), "nonce": NONCE},
    )
    assert first.status_code == 200

    changed = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(
                keys,
                email="renamed@example.com",
                nonce="nonce-update-email-2",
            ),
            "nonce": "nonce-update-email-2",
        },
    )
    assert changed.status_code == 200
    assert decode_access_token(changed.json()["access_token"]) == (
        decode_access_token(first.json()["access_token"])
    )

    identity = await db_session.scalar(select(ExternalIdentity))
    assert identity is not None
    assert identity.email == "renamed@example.com"


async def test_google_endpoint_does_not_auto_link_existing_password_email(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    await register_user(client, "google.user@example.com")
    verifier, _ = _verifier(keys)
    google_override(verifier)

    response = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="nonce-disabled-2"),
            "nonce": "nonce-disabled-2",
        },
    )

    assert response.status_code == 409
    assert "already exists" in response.json()["detail"]
    identity_count = (
        await db_session.execute(
            select(func.count()).select_from(ExternalIdentity)
        )
    ).scalar_one()
    assert identity_count == 0
    headers = await login_user(
        client,
        "google.user@example.com",
        TEST_PASSWORD,
    )
    assert headers["Authorization"].startswith("Bearer ")


async def test_google_endpoint_rejects_disabled_user(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)
    first = await client.post(
        GOOGLE_URL,
        json={"id_token": _token(keys), "nonce": NONCE},
    )
    assert first.status_code == 200
    user_id = decode_access_token(first.json()["access_token"])
    user = await db_session.get(User, user_id)
    assert user is not None
    user.is_active = False
    await db_session.commit()

    response = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="nonce-disabled-2"),
            "nonce": "nonce-disabled-2",
        },
    )

    assert response.status_code == 403
    assert "disabled" in response.json()["detail"]


async def test_google_endpoint_maps_verification_errors_without_token_leak(
    client: AsyncClient,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)
    bad_token = _token(keys, aud="wrong-client")
    expired_token = _token(keys, exp=int(time.time()) - 5)

    bad = await client.post(
        GOOGLE_URL,
        json={"id_token": bad_token, "nonce": NONCE},
    )
    expired = await client.post(
        GOOGLE_URL,
        json={"id_token": expired_token, "nonce": NONCE},
    )
    bad_nonce = await client.post(
        GOOGLE_URL,
        json={"id_token": _token(keys), "nonce": "different-nonce-1"},
    )
    unverified = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, email_verified=False),
            "nonce": NONCE,
        },
    )

    assert bad.status_code == 401
    assert expired.status_code == 401
    assert bad_nonce.status_code == 401
    assert unverified.status_code == 403
    assert bad.headers.get("www-authenticate") == "Bearer"
    assert bad_token not in bad.text
    assert expired_token not in expired.text


async def test_google_endpoint_unconfigured_returns_503(
    client: AsyncClient,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys, client_ids=())
    google_override(verifier)

    response = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="nonce-disabled-2"),
            "nonce": "nonce-disabled-2",
        },
    )

    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]


async def test_google_endpoint_validates_request_shape(client: AsyncClient):
    short = await client.post(
        GOOGLE_URL,
        json={"id_token": "short", "nonce": NONCE},
    )
    long_nonce = await client.post(
        GOOGLE_URL,
        json={"id_token": "a" * 40, "nonce": "n" * 200},
    )

    assert short.status_code == 422
    assert long_nonce.status_code == 422


async def test_google_endpoint_service_unavailable_maps_to_503(
    client: AsyncClient,
    keys,
    google_override,
):
    class FailingVerifier:
        async def verify(self, id_token: str, nonce: str | None = None):
            raise ServiceUnavailableError(
                "Google Sign-In is temporarily unavailable."
            )

    google_override(FailingVerifier())
    response = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="nonce-disabled-2"),
            "nonce": "nonce-disabled-2",
        },
    )

    assert response.status_code == 503
    assert "temporarily unavailable" in response.json()["detail"]


async def test_google_endpoint_does_not_accept_application_jwt(
    client: AsyncClient,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)
    app_token = jwt.encode(
        _payload(),
        "test-secret-key-that-is-at-least-32-chars",
        algorithm="HS256",
    )

    response = await client.post(
        GOOGLE_URL,
        json={"id_token": app_token, "nonce": NONCE},
    )

    assert response.status_code == 401
    assert app_token not in response.text


async def test_google_endpoint_expired_expiration_matches_app_token_ttl(
    client: AsyncClient,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)

    response = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="nonce-disabled-2"),
            "nonce": "nonce-disabled-2",
        },
    )

    assert response.status_code == 200
    payload = jwt.decode(
        response.json()["access_token"],
        "test-secret-key-that-is-at-least-32-chars",
        algorithms=["HS256"],
    )
    assert payload["type"] == "access"
    assert payload["exp"] - payload["iat"] == int(
        timedelta(minutes=30).total_seconds()
    )


async def test_google_endpoint_internal_error_does_not_leak_details(
    client: AsyncClient,
    keys,
    google_override,
):
    class CustomVerifier:
        async def verify(self, id_token: str, nonce: str | None = None):
            raise UnauthorizedError("Invalid or expired Google ID token.")

    google_override(CustomVerifier())
    token = _token(keys)
    response = await client.post(
        GOOGLE_URL,
        json={"id_token": token, "nonce": NONCE},
    )
    assert response.status_code == 401
    assert token not in response.text
    assert str(keys[KID][0]) not in response.text


async def test_google_endpoint_rejects_replayed_nonce_and_hashes_storage(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    from app.models import ConsumedOidcNonce

    verifier, _ = _verifier(keys)
    google_override(verifier)
    replay_nonce = "unique-replay-nonce-123"
    token = _token(keys, nonce=replay_nonce)

    first = await client.post(
        GOOGLE_URL,
        json={"id_token": token, "nonce": replay_nonce},
    )
    assert first.status_code == 200

    replayed = await client.post(
        GOOGLE_URL,
        json={"id_token": token, "nonce": replay_nonce},
    )
    assert replayed.status_code == 401
    assert replay_nonce not in replayed.text
    assert token not in replayed.text

    stored_nonces = list(
        (await db_session.execute(select(ConsumedOidcNonce))).scalars()
    )
    assert len(stored_nonces) == 1
    assert stored_nonces[0].provider == "google"
    assert stored_nonces[0].nonce_hash != replay_nonce
    assert len(stored_nonces[0].nonce_hash) == 64

    user_count = (
        await db_session.execute(select(func.count()).select_from(User))
    ).scalar_one()
    identity_count = (
        await db_session.execute(
            select(func.count()).select_from(ExternalIdentity)
        )
    ).scalar_one()
    assert user_count == 1
    assert identity_count == 1


async def test_google_endpoint_rate_limit_enforced_and_resets(
    client: AsyncClient,
    keys,
    google_override,
    monkeypatch,
):
    from app.cache.service import NullCache
    from app.core.config import settings

    now = [1000.0]
    app.state.cache = NullCache(clock=lambda: now[0])
    monkeypatch.setattr(settings, "google_auth_rate_limit_requests", 3)
    monkeypatch.setattr(settings, "google_auth_rate_limit_window_seconds", 60)

    verifier, _ = _verifier(keys)
    google_override(verifier)

    for idx in range(3):
        nonce = f"rate-limit-nonce-{idx}"
        resp = await client.post(
            GOOGLE_URL,
            json={"id_token": _token(keys, nonce=nonce), "nonce": nonce},
            headers={"X-Forwarded-For": f"203.0.113.{idx + 1}"},
        )
        assert resp.status_code == 200

    blocked = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="rate-limit-nonce-blocked"),
            "nonce": "rate-limit-nonce-blocked",
        },
        headers={"X-Forwarded-For": "198.51.100.99"},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) == 60
    assert "Too many Google sign-in attempts" in blocked.json()["detail"]

    now[0] += 61.0
    after_reset = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="rate-limit-nonce-after"),
            "nonce": "rate-limit-nonce-after",
        },
    )
    assert after_reset.status_code == 200


async def test_google_endpoint_rate_limit_redis_unavailable_falls_back(
    client: AsyncClient,
    keys,
    google_override,
    monkeypatch,
):
    from redis.exceptions import ConnectionError as RedisConnectionError

    from app.cache.service import RedisCache
    from app.core.config import settings

    class BrokenRedis:
        async def eval(self, *args, **kwargs):
            raise RedisConnectionError("redis down")

    app.state.cache = RedisCache(BrokenRedis(), prefix="test-rl")
    monkeypatch.setattr(settings, "google_auth_rate_limit_requests", 2)
    monkeypatch.setattr(settings, "google_auth_rate_limit_window_seconds", 30)

    verifier, _ = _verifier(keys)
    google_override(verifier)

    for idx in range(2):
        nonce = f"redis-down-nonce-{idx}"
        resp = await client.post(
            GOOGLE_URL,
            json={"id_token": _token(keys, nonce=nonce), "nonce": nonce},
        )
        assert resp.status_code == 200

    blocked = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="redis-down-nonce-3"),
            "nonce": "redis-down-nonce-3",
        },
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


async def test_rate_limiter_concurrent_increments_are_atomic():
    import asyncio

    from app.cache.service import NullCache

    cache = NullCache()
    results = await asyncio.gather(
        *[
            cache.increment_rate_limit(
                "v1:rate_limit:auth_google:concurrent",
                window_seconds=60,
            )
            for _ in range(10)
        ]
    )
    counts = sorted(count for count, _ in results)
    assert counts == list(range(1, 11))
