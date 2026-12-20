import pytest
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import require_role
from app.core.exceptions import ForbiddenError
from app.core.roles import UserRole
from app.models import User
from app.repositories import UserRepository
from app.schemas.user import UserUpdate
from tests.helpers import TEST_PASSWORD, register_and_login, register_user


def _user(role: str) -> User:
    return User(email=f"{role}@example.com", role=role, is_active=True)


# --- Role persistence -----------------------------------------------------


async def test_new_users_default_to_user_role(client, db_session):
    await register_user(client, "default@example.com")

    user = await UserRepository(db_session).get_by_email("default@example.com")

    assert user is not None
    assert user.role == UserRole.USER.value


async def test_curator_and_admin_roles_persist(db_session):
    curator = User(email="curator@example.com", role="curator")
    admin = User(email="admin@example.com", role="admin")
    db_session.add_all([curator, admin])
    await db_session.flush()
    db_session.expunge_all()

    repository = UserRepository(db_session)
    assert (await repository.get_by_email("curator@example.com")).role == "curator"
    assert (await repository.get_by_email("admin@example.com")).role == "admin"


async def test_invalid_role_is_rejected_by_the_database(db_session):
    db_session.add(User(email="invalid@example.com", role="superadmin"))

    with pytest.raises(IntegrityError):
        await db_session.flush()

    await db_session.rollback()


# --- Privilege escalation -------------------------------------------------


async def test_registration_cannot_assign_a_role(client, db_session):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "escalate@example.com",
            "password": TEST_PASSWORD,
            "role": "admin",
        },
    )

    assert response.status_code == 201, response.text
    user = await UserRepository(db_session).get_by_email("escalate@example.com")
    assert user.role == "user"
    assert response.json()["role"] == "user"


async def test_profile_update_cannot_change_role(client, db_session):
    user, headers = await register_and_login(client, "profile@example.com")

    response = await client.patch(
        f"/api/v1/users/{user['id']}",
        json={"full_name": "Updated", "role": "admin"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    stored = await UserRepository(db_session).get_by_email("profile@example.com")
    assert stored.role == "user"
    assert stored.full_name == "Updated"


def test_user_update_schema_has_no_role_field():
    assert "role" not in UserUpdate.model_fields


# --- Authorization dependency --------------------------------------------


async def test_curator_level_allows_curator_and_admin():
    dependency = require_role(UserRole.CURATOR, UserRole.ADMIN)

    curator = _user("curator")
    admin = _user("admin")
    assert await dependency(curator) is curator
    assert await dependency(admin) is admin

    with pytest.raises(ForbiddenError):
        await dependency(_user("user"))


async def test_admin_level_allows_only_admin():
    dependency = require_role(UserRole.ADMIN)

    admin = _user("admin")
    assert await dependency(admin) is admin

    for role in ("user", "curator"):
        with pytest.raises(ForbiddenError):
            await dependency(_user(role))


def test_require_role_needs_at_least_one_role():
    with pytest.raises(ValueError, match="at least one role"):
        require_role()


async def test_invalid_persisted_role_is_forbidden():
    dependency = require_role(UserRole.ADMIN)

    with pytest.raises(ForbiddenError):
        await dependency(_user("superadmin"))
