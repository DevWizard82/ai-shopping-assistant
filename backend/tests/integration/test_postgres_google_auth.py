import asyncio
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_google_verifier
from app.core.security import decode_access_token
from app.main import app
from app.models import ExternalIdentity, User
from app.services.auth import AuthService
from app.services.google_auth import GoogleIdentity
from tests.helpers import TEST_PASSWORD, login_user, register_user
from tests.test_google_auth import (
    KID,
    NONCE,
    OTHER_KID,
    _make_key,
    _token,
    _verifier,
)

pytestmark = [pytest.mark.integration, pytest.mark.postgres]
GOOGLE_URL = "/api/v1/auth/google"


@pytest.fixture(scope="module")
def keys():
    first_private, first_jwk = _make_key(KID)
    second_private, second_jwk = _make_key(OTHER_KID)
    return {
        KID: (first_private, first_jwk),
        OTHER_KID: (second_private, second_jwk),
    }


@pytest.fixture
def google_override():
    def apply(verifier) -> None:
        app.dependency_overrides[get_google_verifier] = lambda: verifier

    return apply


async def _counts(db_session: AsyncSession) -> tuple[int, int]:
    users = (
        await db_session.execute(select(func.count()).select_from(User))
    ).scalar_one()
    identities = (
        await db_session.execute(
            select(func.count()).select_from(ExternalIdentity)
        )
    ).scalar_one()
    return users, identities


async def test_concurrent_first_login_creates_one_user_and_identity(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    verifier, fetcher = _verifier(keys)
    google_override(verifier)
    nonce_one = "concurrent-first-nonce-1"
    nonce_two = "concurrent-first-nonce-2"

    responses = await asyncio.gather(
        client.post(
            GOOGLE_URL,
            json={"id_token": _token(keys, nonce=nonce_one), "nonce": nonce_one},
        ),
        client.post(
            GOOGLE_URL,
            json={"id_token": _token(keys, nonce=nonce_two), "nonce": nonce_two},
        ),
    )

    assert [response.status_code for response in responses] == [200, 200]
    user_ids = {
        decode_access_token(response.json()["access_token"])
        for response in responses
    }
    assert len(user_ids) == 1
    assert await _counts(db_session) == (1, 1)
    assert fetcher.calls == 1


async def test_concurrent_different_google_accounts_same_email_conflict_cleanly(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)

    responses = await asyncio.gather(
        client.post(
            GOOGLE_URL,
            json={
                "id_token": _token(
                    keys,
                    sub="google-subject-a",
                    nonce="concurrent-sub-a-nonce",
                ),
                "nonce": "concurrent-sub-a-nonce",
            },
        ),
        client.post(
            GOOGLE_URL,
            json={
                "id_token": _token(
                    keys,
                    sub="google-subject-b",
                    nonce="concurrent-sub-b-nonce",
                ),
                "nonce": "concurrent-sub-b-nonce",
            },
        ),
    )

    statuses = sorted(response.status_code for response in responses)
    assert statuses == [200, 409]
    assert await _counts(db_session) == (1, 1)


async def test_identity_uniqueness_and_check_constraints(
    client: AsyncClient,
    db_session: AsyncSession,
):
    first = await register_user(client, "identity-one@example.com")
    second = await register_user(client, "identity-two@example.com")

    db_session.add(
        ExternalIdentity(
            user_id=UUID(first["id"]),
            provider="google",
            subject="duplicate-subject",
            email="identity-one@example.com",
            email_verified=True,
        )
    )
    await db_session.commit()

    db_session.add(
        ExternalIdentity(
            user_id=UUID(second["id"]),
            provider="google",
            subject="duplicate-subject",
            email="identity-two@example.com",
            email_verified=False,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    db_session.add(
        ExternalIdentity(
            user_id=UUID(second["id"]),
            provider="apple",
            subject="duplicate-subject",
            email=None,
            email_verified=False,
        )
    )
    await db_session.commit()

    db_session.add(
        ExternalIdentity(
            user_id=UUID(second["id"]),
            provider="google",
            subject="   ",
            email=None,
            email_verified=False,
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    identities = (
        await db_session.execute(select(func.count()).select_from(ExternalIdentity))
    ).scalar_one()
    assert identities == 2


async def test_identity_conflict_race_rolls_back_orphan_user(
    client: AsyncClient,
    session_factory,
    db_session: AsyncSession,
    monkeypatch,
):
    session = session_factory()
    try:
        service = AuthService(session)
        initial = GoogleIdentity(
            subject="race-subject",
            email="racing-owner@example.com",
            email_verified=True,
            name="Initial",
        )
        owner = await service.login_with_google(initial)
        await session.commit()
        owner_id = owner.id

        original = service.external_identities.get_by_provider_subject
        calls = 0

        async def first_lookup_misses(provider: str, subject: str):
            nonlocal calls
            calls += 1
            if calls == 1:
                return None
            return await original(provider, subject)

        monkeypatch.setattr(
            service.external_identities,
            "get_by_provider_subject",
            first_lookup_misses,
        )

        resolved = await service.login_with_google(
            GoogleIdentity(
                subject="race-subject",
                email="new-email@example.com",
                email_verified=True,
                name="Renamed",
            )
        )

        assert resolved.id == owner_id
        assert await _counts(session) == (1, 1)
        identity = await session.scalar(select(ExternalIdentity))
        assert identity is not None
        assert identity.email == "new-email@example.com"
        await session.commit()
    finally:
        await session.close()


async def test_google_login_persists_resolves_and_rejects_linking(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)
    first = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(
                keys,
                email="persisted@example.com",
                nonce="persisted-nonce-1",
            ),
            "nonce": "persisted-nonce-1",
        },
    )
    second = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(
                keys,
                email="persisted@example.com",
                nonce="persisted-nonce-2",
            ),
            "nonce": "persisted-nonce-2",
        },
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert decode_access_token(first.json()["access_token"]) == (
        decode_access_token(second.json()["access_token"])
    )
    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {first.json()['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "persisted@example.com"

    await register_user(client, "password-only@example.com")
    conflict = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(
                keys,
                sub="google-subject-password",
                email="password-only@example.com",
            ),
            "nonce": NONCE,
        },
    )
    assert conflict.status_code == 409
    headers = await login_user(
        client,
        "password-only@example.com",
        TEST_PASSWORD,
    )
    assert headers["Authorization"].startswith("Bearer ")
    assert await _counts(db_session) == (2, 1)


async def test_google_login_rejects_disabled_and_cascades_on_user_delete(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    verifier, _ = _verifier(keys)
    google_override(verifier)
    token = _token(keys, email="lifecycle@example.com")
    response = await client.post(
        GOOGLE_URL,
        json={"id_token": token, "nonce": NONCE},
    )
    assert response.status_code == 200
    user_id = decode_access_token(response.json()["access_token"])

    user = await db_session.get(User, user_id)
    assert user is not None
    user.is_active = False
    await db_session.commit()

    disabled = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(
                keys,
                email="lifecycle@example.com",
                nonce="disabled-nonce-2",
            ),
            "nonce": "disabled-nonce-2",
        },
    )
    assert disabled.status_code == 403

    user = await db_session.get(User, user_id)
    assert user is not None
    await db_session.delete(user)
    await db_session.commit()
    identity_count = (
        await db_session.execute(
            select(func.count()).select_from(ExternalIdentity)
        )
    ).scalar_one()
    assert identity_count == 0


async def test_concurrent_same_nonce_replay_rejected_atomically(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    from app.models import ConsumedOidcNonce

    verifier, _ = _verifier(keys)
    google_override(verifier)
    replay_nonce = "pg-concurrent-replay-nonce"
    token = _token(keys, email="replay-pg@example.com", nonce=replay_nonce)

    responses = await asyncio.gather(
        client.post(
            GOOGLE_URL,
            json={"id_token": token, "nonce": replay_nonce},
        ),
        client.post(
            GOOGLE_URL,
            json={"id_token": token, "nonce": replay_nonce},
        ),
    )

    statuses = sorted(response.status_code for response in responses)
    assert statuses == [200, 401]
    assert await _counts(db_session) == (1, 1)

    nonces = list(
        (await db_session.execute(select(ConsumedOidcNonce))).scalars()
    )
    assert len(nonces) == 1
    assert nonces[0].nonce_hash != replay_nonce
    assert len(nonces[0].nonce_hash) == 64


async def test_expired_consumed_nonces_are_cleaned_up(
    client: AsyncClient,
    db_session: AsyncSession,
    keys,
    google_override,
):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.models import ConsumedOidcNonce

    verifier, _ = _verifier(keys)
    google_override(verifier)

    first = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="cleanup-nonce-1"),
            "nonce": "cleanup-nonce-1",
        },
    )
    assert first.status_code == 200

    await db_session.execute(
        update(ConsumedOidcNonce).values(
            expires_at=datetime.now(UTC) - timedelta(minutes=5)
        )
    )
    await db_session.commit()

    second = await client.post(
        GOOGLE_URL,
        json={
            "id_token": _token(keys, nonce="cleanup-nonce-2"),
            "nonce": "cleanup-nonce-2",
        },
    )
    assert second.status_code == 200

    db_session.expire_all()
    rows = list(
        (await db_session.execute(select(ConsumedOidcNonce))).scalars()
    )
    assert len(rows) == 1


async def test_google_endpoint_rate_limit_concurrent_requests(
    client: AsyncClient,
    keys,
    google_override,
    monkeypatch,
):
    from app.core.config import settings

    monkeypatch.setattr(settings, "google_auth_rate_limit_requests", 2)
    monkeypatch.setattr(settings, "google_auth_rate_limit_window_seconds", 60)

    verifier, _ = _verifier(keys)
    google_override(verifier)

    responses = await asyncio.gather(
        *[
            client.post(
                GOOGLE_URL,
                json={
                    "id_token": _token(
                        keys,
                        sub=f"pg-concurrent-rl-sub-{idx}",
                        email=f"pg-concurrent-rl-{idx}@example.com",
                        nonce=f"pg-concurrent-rl-{idx}",
                    ),
                    "nonce": f"pg-concurrent-rl-{idx}",
                },
            )
            for idx in range(4)
        ]
    )
    statuses = sorted(resp.status_code for resp in responses)
    assert statuses == [200, 200, 429, 429]
