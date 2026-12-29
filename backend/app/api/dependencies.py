from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache.service import CacheService
from app.core.config import settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.roles import UserRole
from app.core.security import decode_access_token
from app.db.session import AsyncSessionLocal, get_db
from app.integrations.retailer import DEFAULT_ADAPTER_REGISTRY, AdapterRegistry
from app.models import User
from app.repositories import UserRepository
from app.services.google_auth import GoogleTokenVerifier

AUTH_COOKIE_NAME = "aisa_access_token"
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    raw_token = (
        credentials.credentials
        if credentials and credentials.credentials
        else request.cookies.get(AUTH_COOKIE_NAME)
    )
    if not raw_token:
        raise UnauthorizedError("Not authenticated")

    user_id = decode_access_token(raw_token)
    user = await UserRepository(session).get_by_id(user_id)

    if user is None or not user.is_active:
        raise UnauthorizedError("Could not validate credentials")

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: UserRole):
    """Build a dependency requiring one of ``roles``.

    Authentication stays in ``get_current_user``: missing or invalid
    credentials are 401, while an authenticated user without the role is 403.
    """
    allowed = frozenset(UserRole(role) for role in roles)
    if not allowed:
        raise ValueError("require_role needs at least one role")

    async def dependency(current_user: CurrentUser) -> User:
        try:
            actual = UserRole(current_user.role)
        except ValueError as exc:
            raise ForbiddenError("Insufficient permissions") from exc

        if actual not in allowed:
            raise ForbiddenError("Insufficient permissions")
        return current_user

    return dependency


CuratorUser = Annotated[
    User,
    Depends(require_role(UserRole.CURATOR, UserRole.ADMIN)),
]
AdminUser = Annotated[User, Depends(require_role(UserRole.ADMIN))]


async def get_cache(request: Request) -> CacheService:
    return request.app.state.cache


async def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return AsyncSessionLocal


@lru_cache
def _default_google_verifier() -> GoogleTokenVerifier:
    return GoogleTokenVerifier(
        settings.google_client_id_list,
        cache_ttl_seconds=settings.google_jwks_cache_ttl_seconds,
        require_nonce=settings.google_require_nonce,
    )


async def get_google_verifier() -> GoogleTokenVerifier:
    return _default_google_verifier()


async def get_adapter_registry() -> AdapterRegistry:
    return DEFAULT_ADAPTER_REGISTRY


CacheDep = Annotated[CacheService, Depends(get_cache)]
SessionFactoryDep = Annotated[
    async_sessionmaker[AsyncSession], Depends(get_session_factory)
]
AdapterRegistryDep = Annotated[AdapterRegistry, Depends(get_adapter_registry)]

__all__ = [
    "AdapterRegistryDep",
    "AdminUser",
    "CacheDep",
    "CuratorUser",
    "CurrentUser",
    "SessionFactoryDep",
    "bearer_scheme",
    "get_adapter_registry",
    "get_cache",
    "get_current_user",
    "get_db",
    "get_google_verifier",
    "get_session_factory",
    "require_role",
]
