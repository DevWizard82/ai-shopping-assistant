from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.service import CacheService
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User
from app.repositories import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Not authenticated")

    user_id = decode_access_token(credentials.credentials)
    user = await UserRepository(session).get_by_id(user_id)

    if user is None or not user.is_active:
        raise UnauthorizedError("Could not validate credentials")

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_admin(current_user: CurrentUser) -> User:
    if current_user.role != "admin":
        raise ForbiddenError("Admin privileges required")
    return current_user


AdminUser = Annotated[User, Depends(get_current_admin)]


async def get_cache(request: Request) -> CacheService:
    return request.app.state.cache


CacheDep = Annotated[CacheService, Depends(get_cache)]

__all__ = [
    "AdminUser",
    "CacheDep",
    "CurrentUser",
    "bearer_scheme",
    "get_cache",
    "get_current_admin",
    "get_current_user",
    "get_db",
]
