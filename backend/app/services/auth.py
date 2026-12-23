from urllib.parse import urlencode

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import (
    create_password_reset_token,
    decode_password_reset_token,
    hash_password,
    verify_password,
)
from app.models import User
from app.repositories import UserRepository
from app.schemas.auth import ForgotPasswordResponse
from app.schemas.user import UserCreate
from app.services.email import EmailService
from app.services.user import UserService


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.users = UserRepository(session)
        self.user_service = UserService(session)
        self.email_service = EmailService()

    async def register(self, user_data: UserCreate) -> User:
        if user_data.role == "admin" and settings.environment not in {
            "development",
            "test",
        }:
            raise ForbiddenError("Admin registration is disabled in this environment")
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

    async def request_password_reset(self, email: str) -> ForgotPasswordResponse:
        user = await self.users.get_by_email(email)
        expires = settings.password_reset_expire_minutes
        delivery = "smtp" if settings.smtp_host else "log"
        dev_reset_url: str | None = None

        if user is not None and user.is_active:
            token = create_password_reset_token(user.id)
            base_url = settings.frontend_url.rstrip("/")
            reset_url = f"{base_url}/reset-password?{urlencode({'token': token})}"
            delivery = await self.email_service.send_password_reset_email(
                to_email=user.email,
                reset_url=reset_url,
                expires_minutes=expires,
            )
            if delivery == "log" and settings.environment in {"development", "test"}:
                dev_reset_url = reset_url

        return ForgotPasswordResponse(
            message=(
                "If an account exists for that address, a password reset link "
                "has been sent to your email."
            ),
            expires_in_minutes=expires,
            delivery=delivery,
            dev_reset_url=dev_reset_url,
        )

    async def reset_password(self, token: str, new_password: str) -> None:
        user_id = decode_password_reset_token(token)
        user = await self.users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Invalid or expired password reset link")

        user.hashed_password = hash_password(new_password)
        await self.session.commit()
