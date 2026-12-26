import asyncio

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PasswordResetOtp
from app.services.email import EmailService
from tests.helpers import TEST_PASSWORD, login_user, register_user

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


@pytest.fixture
def outbox(monkeypatch):
    sent: list[str] = []

    async def fake_send(
        self,
        *,
        to_email: str,
        otp: str,
        expires_minutes: int,
    ) -> str:
        sent.append(otp)
        return "log"

    monkeypatch.setattr(
        EmailService,
        "send_password_reset_otp_email",
        fake_send,
    )
    return sent


async def test_concurrent_completion_consumes_otp_once(
    client: AsyncClient,
    outbox,
):
    email = "otp-concurrent@example.com"
    await register_user(client, email)
    request = await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": email},
    )
    assert request.status_code == 200
    otp = outbox[-1]

    verify = await client.post(
        "/api/v1/auth/password-reset/verify",
        json={"email": email, "otp": otp},
    )
    assert verify.status_code == 200
    reset_token = verify.json()["reset_token"]

    first_password = "ConcurrentPasswordOne9!"
    second_password = "ConcurrentPasswordTwo9!"
    responses = await asyncio.gather(
        client.post(
            "/api/v1/auth/password-reset/complete",
            json={"reset_token": reset_token, "new_password": first_password},
        ),
        client.post(
            "/api/v1/auth/password-reset/complete",
            json={"reset_token": reset_token, "new_password": second_password},
        ),
    )
    statuses = sorted(response.status_code for response in responses)
    assert statuses == [200, 400]

    winner_password = (
        first_password
        if responses[0].status_code == 200
        else second_password
    )
    loser_password = (
        second_password if winner_password == first_password else first_password
    )

    headers = await login_user(client, email, password=winner_password)
    assert headers["Authorization"].startswith("Bearer ")

    loser_login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": loser_password},
    )
    assert loser_login.status_code == 401
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": TEST_PASSWORD},
    )
    assert old_login.status_code == 401


async def test_expired_otp_rows_are_cleaned_up_on_request(
    client: AsyncClient,
    outbox,
    db_session: AsyncSession,
):
    email = "otp-cleanup@example.com"
    user = await register_user(client, email)
    request = await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": email},
    )
    assert request.status_code == 200

    from datetime import UTC, datetime, timedelta
    from uuid import UUID

    await db_session.execute(
        update(PasswordResetOtp).values(
            expires_at=datetime.now(UTC) - timedelta(hours=48)
        )
    )
    await db_session.commit()

    await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": email},
    )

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
    assert len(rows) == 1
