from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.models import User

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


async def test_role_column_default_and_check_constraint(engine):
    async with engine.connect() as connection:
        row = (
            await connection.execute(
                text(
                    "SELECT is_nullable, column_default "
                    "FROM information_schema.columns "
                    "WHERE table_name = 'users' AND column_name = 'role'"
                )
            )
        ).one()
        constraints = await connection.scalar(
            text("SELECT count(*) FROM pg_constraint WHERE conname = 'ck_users_role'")
        )

    assert row.is_nullable == "NO"
    assert "user" in row.column_default
    assert constraints == 1


async def test_new_user_receives_default_role(db_session):
    user = User(email=f"default-{uuid4()}@example.com")
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)

    assert user.role == "user"


async def test_invalid_role_is_rejected(db_session):
    db_session.add(User(email=f"invalid-{uuid4()}@example.com", role="superadmin"))

    with pytest.raises(IntegrityError):
        await db_session.flush()

    await db_session.rollback()
