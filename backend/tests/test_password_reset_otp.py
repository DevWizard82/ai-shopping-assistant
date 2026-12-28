import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import PasswordResetOtp
from app.services.email import (
    EmailService,
    build_password_reset_otp_message,
)
from tests.helpers import TEST_PASSWORD, login_user, register_user

REQUEST_URL = "/api/v1/auth/password-reset/request"
VERIFY_URL = "/api/v1/auth/password-reset/verify"
COMPLETE_URL = "/api/v1/auth/password-reset/complete"
NEW_PASSWORD = "NewStrongPassword9!"


@pytest.fixture
def outbox(monkeypatch):
    sent: list[dict] = []

    async def fake_send(
        self,
        *,
        to_email: str,
        otp: str,
        expires_minutes: int,
    ) -> str:
        sent.append(
            {"to": to_email, "otp": otp, "expires": expires_minutes}
        )
        return "log"

    monkeypatch.setattr(
        EmailService,
        "send_password_reset_otp_email",
        fake_send,
    )
    return sent


async def request_otp(client: AsyncClient, email: str):
    response = await client.post(REQUEST_URL, json={"email": email})
    assert response.status_code == 200, response.text
    return response


async def request_and_get_otp(
    client: AsyncClient,
    outbox: list[dict],
    email: str,
) -> str:
    await request_otp(client, email)
    assert len(outbox) >= 1
    return outbox[-1]["otp"]


async def verify_otp(
    client: AsyncClient,
    email: str,
    otp: str,
):
    return await client.post(
        VERIFY_URL,
        json={"email": email, "otp": otp},
    )


async def test_valid_otp_full_reset_flow(
    client: AsyncClient,
    outbox,
):
    await register_user(client, "otp-valid@example.com")
    otp = await request_and_get_otp(
        client,
        outbox,
        "otp-valid@example.com",
    )
    assert len(otp) == 6
    assert otp.isdigit()

    verify = await verify_otp(client, "otp-valid@example.com", otp)
    assert verify.status_code == 200, verify.text
    payload = verify.json()
    assert set(payload) == {"reset_token", "expires_in_minutes"}
    assert payload["expires_in_minutes"] == settings.password_reset_otp_expire_minutes
    assert otp not in verify.text

    complete = await client.post(
        COMPLETE_URL,
        json={"reset_token": payload["reset_token"], "new_password": NEW_PASSWORD},
    )
    assert complete.status_code == 200, complete.text
    assert complete.json()["message"]

    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "otp-valid@example.com", "password": TEST_PASSWORD},
    )
    assert old_login.status_code == 401

    headers = await login_user(
        client,
        "otp-valid@example.com",
        password=NEW_PASSWORD,
    )
    assert headers["Authorization"].startswith("Bearer ")


async def test_otp_is_stored_only_as_hash(
    client: AsyncClient,
    outbox,
    db_session: AsyncSession,
):
    user = await register_user(client, "otp-hashed@example.com")
    otp = await request_and_get_otp(
        client,
        outbox,
        "otp-hashed@example.com",
    )

    result = await db_session.execute(
        select(PasswordResetOtp).where(
            PasswordResetOtp.user_id == UUID(user["id"])
        )
    )
    records = list(result.scalars().all())
    assert len(records) == 1
    assert records[0].otp_hash != otp
    assert len(records[0].otp_hash) == 64
    assert records[0].used_at is None


async def test_invalid_otp_is_rejected_and_counted(
    client: AsyncClient,
    outbox,
    db_session: AsyncSession,
):
    user = await register_user(client, "otp-invalid@example.com")
    otp = await request_and_get_otp(
        client,
        outbox,
        "otp-invalid@example.com",
    )
    wrong = "000000" if otp != "000000" else "111111"

    response = await verify_otp(client, "otp-invalid@example.com", wrong)
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or expired verification code."
    assert wrong not in response.text

    record = (
        await db_session.execute(
            select(PasswordResetOtp).where(
                PasswordResetOtp.user_id == UUID(user["id"])
            )
        )
    ).scalar_one()
    await db_session.refresh(record)
    assert record.attempts == 1
    assert record.used_at is None


async def test_expired_otp_is_rejected(
    client: AsyncClient,
    outbox,
    db_session: AsyncSession,
):
    await register_user(client, "otp-expired@example.com")
    otp = await request_and_get_otp(
        client,
        outbox,
        "otp-expired@example.com",
    )
    await db_session.execute(
        update(PasswordResetOtp).values(
            expires_at=datetime.now(UTC) - timedelta(seconds=1)
        )
    )
    await db_session.commit()

    response = await verify_otp(client, "otp-expired@example.com", otp)
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or expired verification code."


async def test_reused_otp_and_reset_token_are_rejected(
    client: AsyncClient,
    outbox,
):
    await register_user(client, "otp-reuse@example.com")
    otp = await request_and_get_otp(
        client,
        outbox,
        "otp-reuse@example.com",
    )
    verify = await verify_otp(client, "otp-reuse@example.com", otp)
    assert verify.status_code == 200
    reset_token = verify.json()["reset_token"]

    complete = await client.post(
        COMPLETE_URL,
        json={"reset_token": reset_token, "new_password": NEW_PASSWORD},
    )
    assert complete.status_code == 200

    replay_complete = await client.post(
        COMPLETE_URL,
        json={"reset_token": reset_token, "new_password": "AnotherPassword9!"},
    )
    assert replay_complete.status_code == 400

    replay_verify = await verify_otp(client, "otp-reuse@example.com", otp)
    assert replay_verify.status_code == 400


async def test_attempt_limit_blocks_further_verification(
    client: AsyncClient,
    outbox,
    monkeypatch,
):
    monkeypatch.setattr(settings, "password_reset_otp_max_attempts", 3)
    await register_user(client, "otp-attempts@example.com")
    otp = await request_and_get_otp(
        client,
        outbox,
        "otp-attempts@example.com",
    )
    wrong = "000000" if otp != "000000" else "111111"

    for _ in range(3):
        response = await verify_otp(
            client,
            "otp-attempts@example.com",
            wrong,
        )
        assert response.status_code == 400

    blocked = await verify_otp(client, "otp-attempts@example.com", otp)
    assert blocked.status_code == 429
    assert "Too many verification attempts" in blocked.json()["detail"]
    assert "retry-after" in blocked.headers


async def test_resend_cooldown_suppresses_immediate_resend(
    client: AsyncClient,
    outbox,
    db_session: AsyncSession,
):
    await register_user(client, "otp-cooldown@example.com")
    first = await request_otp(client, "otp-cooldown@example.com")
    assert first.json()["resend_after_seconds"] == (
        settings.password_reset_otp_resend_cooldown_seconds
    )
    first_otp = outbox[-1]["otp"]

    second = await request_otp(client, "otp-cooldown@example.com")
    assert second.json() == first.json()
    assert len(outbox) == 1

    await db_session.execute(
        update(PasswordResetOtp).values(
            created_at=datetime.now(UTC)
            - timedelta(seconds=settings.password_reset_otp_resend_cooldown_seconds + 5)
        )
    )
    await db_session.commit()

    await request_otp(client, "otp-cooldown@example.com")
    assert len(outbox) == 2
    second_otp = outbox[-1]["otp"]

    rows = list((await db_session.execute(select(PasswordResetOtp))).scalars())
    assert len(rows) == 2
    assert sum(1 for row in rows if row.used_at is not None) == 1

    old_verify = await verify_otp(
        client,
        "otp-cooldown@example.com",
        first_otp,
    )
    assert old_verify.status_code == 400
    new_verify = await verify_otp(
        client,
        "otp-cooldown@example.com",
        second_otp,
    )
    assert new_verify.status_code == 200


async def test_account_request_limit_is_enforced(
    client: AsyncClient,
    outbox,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "password_reset_otp_resend_cooldown_seconds",
        0,
    )
    monkeypatch.setattr(
        settings,
        "password_reset_otp_max_requests_per_account",
        2,
    )
    await register_user(client, "otp-account-limit@example.com")

    for _ in range(4):
        await request_otp(client, "otp-account-limit@example.com")

    assert len(outbox) == 2


async def test_ip_request_limit_is_enforced(
    client: AsyncClient,
    outbox,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "password_reset_otp_resend_cooldown_seconds",
        0,
    )
    monkeypatch.setattr(
        settings,
        "password_reset_otp_max_requests_per_account",
        100,
    )
    monkeypatch.setattr(
        settings,
        "password_reset_otp_max_requests_per_ip",
        2,
    )
    for index in range(3):
        email = f"otp-ip-limit-{index}@example.com"
        await register_user(client, email)
        await request_otp(client, email)

    assert len(outbox) == 2


async def test_unknown_email_returns_generic_responses(
    client: AsyncClient,
    outbox,
):
    await register_user(client, "known-enum@example.com")
    known = await request_otp(client, "known-enum@example.com")
    unknown = await request_otp(client, "unknown-enum@example.com")
    assert known.json() == unknown.json()
    assert len(outbox) == 1

    known_body = known.json()
    assert "otp" not in known_body
    assert "hash" not in known_body
    assert outbox[0]["otp"] not in known.text

    known_otp = outbox[0]["otp"]
    wrong = "000000" if known_otp != "000000" else "111111"
    known_fail = await verify_otp(client, "known-enum@example.com", wrong)
    unknown_fail = await verify_otp(client, "unknown-enum@example.com", wrong)
    assert known_fail.status_code == unknown_fail.status_code == 400
    assert known_fail.json() == unknown_fail.json()


async def test_smtp_failure_leaves_no_usable_otp(
    client: AsyncClient,
    monkeypatch,
    db_session: AsyncSession,
):
    attempted: list[str] = []

    async def failing_send(
        self,
        *,
        to_email: str,
        otp: str,
        expires_minutes: int,
    ) -> str:
        attempted.append(otp)
        raise RuntimeError("smtp unavailable")

    monkeypatch.setattr(
        EmailService,
        "send_password_reset_otp_email",
        failing_send,
    )
    await register_user(client, "otp-smtp-fail@example.com")

    response = await request_otp(client, "otp-smtp-fail@example.com")
    assert response.status_code == 200
    assert "otp" not in response.json()
    assert attempted

    rows = list(
        (
            await db_session.execute(select(PasswordResetOtp))
        ).scalars()
    )
    assert rows == []

    verify = await verify_otp(
        client,
        "otp-smtp-fail@example.com",
        attempted[0],
    )
    assert verify.status_code == 400


async def test_otp_invalidates_other_active_challenges_on_reset(
    client: AsyncClient,
    outbox,
    db_session: AsyncSession,
):
    user = await register_user(client, "otp-invalidate@example.com")
    otp = await request_and_get_otp(
        client,
        outbox,
        "otp-invalidate@example.com",
    )
    verify = await verify_otp(client, "otp-invalidate@example.com", otp)
    assert verify.status_code == 200
    reset_token = verify.json()["reset_token"]

    # Simulate another active challenge that must be invalidated by completion.
    db_session.add(
        PasswordResetOtp(
            user_id=UUID(user["id"]),
            otp_hash="a" * 64,
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
    )
    await db_session.commit()

    complete = await client.post(
        COMPLETE_URL,
        json={"reset_token": reset_token, "new_password": NEW_PASSWORD},
    )
    assert complete.status_code == 200

    db_session.expire_all()
    rows = list(
        (
            await db_session.execute(
                select(PasswordResetOtp).where(
                    PasswordResetOtp.user_id == UUID(user["id"])
                )
            )
        ).scalars()
    )
    assert rows
    assert all(row.used_at is not None for row in rows)


def test_otp_is_not_logged_in_log_delivery_mode(caplog, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", None)
    caplog.set_level(logging.WARNING)

    mode = asyncio.run(
        EmailService().send_password_reset_otp_email(
            to_email="otp-log@example.com",
            otp="654321",
            expires_minutes=10,
        )
    )
    assert mode == "log"
    assert "SMTP_HOST is not configured" in caplog.text
    assert "654321" not in caplog.text
    assert "otp-log@example.com" not in caplog.text


def test_build_password_reset_otp_message_content():
    message = build_password_reset_otp_message(
        to_email="salma@shopai.ma",
        otp="123456",
        expires_minutes=10,
    )
    assert message["To"] == "salma@shopai.ma"
    assert "ShopAI" in message["Subject"]
    body = message.as_string()
    assert "123456" in body
    assert "10 minutes" in body
    assert "Never share this code" in body
    assert "ShopAI" in body
