"""Trusted, server-built execution context for agent tools.

Context originates from the authenticated request and application settings;
model-generated arguments never supply identity, role or ownership.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.cache.service import CacheService, NullCache
from app.core.roles import UserRole


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class AgentContext:
    user_id: UUID
    role: UserRole
    session_id: UUID
    run_id: UUID
    request_id: str
    session_factory: async_sessionmaker[AsyncSession]
    cache: CacheService = field(default_factory=NullCache)
    user_query: str | None = None
    currency: str | None = None
    retailer_discovery_authorized: bool = False
    clock: Callable[[], datetime] = field(default=_utc_now)

    def __post_init__(self) -> None:
        if not isinstance(self.user_id, UUID):
            raise TypeError("user_id must be a UUID")
        if not isinstance(self.session_id, UUID):
            raise TypeError("session_id must be a UUID")
        if not isinstance(self.run_id, UUID):
            raise TypeError("run_id must be a UUID")
        if not isinstance(self.request_id, str) or not self.request_id.strip():
            raise ValueError("request_id must be a non-empty string")
        if not callable(self.clock):
            raise TypeError("clock must be callable")
        if self.user_query is not None and not isinstance(self.user_query, str):
            raise TypeError("user_query must be a string or None")
        if self.currency is not None and (
            not isinstance(self.currency, str)
            or len(self.currency) != 3
            or not self.currency.isascii()
            or not self.currency.isalpha()
        ):
            raise ValueError("currency must be a three-letter ASCII code or None")
        if self.currency is not None:
            object.__setattr__(self, "currency", self.currency.upper())
        if not isinstance(self.retailer_discovery_authorized, bool):
            raise TypeError("retailer_discovery_authorized must be a bool")
        try:
            role = UserRole(self.role)
        except ValueError as exc:
            raise ValueError("role must be a supported user role") from exc
        object.__setattr__(self, "role", role)


# Tools receive the same immutable context; the alias names the contract.
ToolContext = AgentContext
