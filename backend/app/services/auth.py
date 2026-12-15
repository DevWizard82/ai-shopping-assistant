from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import UnauthorizedError
from app.core.security import hash_password, verify_password
from app.models import User
from app.repositories import UserRepository
from app.schemas.user import UserCreate
from app.services.user import UserService


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.users = UserRepository(session)
        self.user_service = UserService(session)

    async def register(self, user_data: UserCreate) -> User:
        return await self.user_service.create_user(
            user_data,
            hash_password(user_data.password),
        )

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.users.get_by_email(email)

        if (
            user is None
            or not user.is_active
            or not verify_password(password, user.hashed_password)
        ):
            raise UnauthorizedError("Incorrect email or password")

        return user
