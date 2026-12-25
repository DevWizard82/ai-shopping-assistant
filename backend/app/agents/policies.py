"""Explicit execution policies for agent tools."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.roles import UserRole

_ROLE_RANK = {
    UserRole.USER: 0,
    UserRole.CURATOR: 1,
    UserRole.ADMIN: 2,
}


@dataclass(frozen=True, slots=True)
class ToolPolicy:
    minimum_role: UserRole = UserRole.USER
    owner_scoped: bool = False
    mutating: bool = False
    requires_confirmation: bool = False
    timeout_seconds: float = 10.0
    max_calls_per_run: int = 3

    def __post_init__(self) -> None:
        try:
            role = UserRole(self.minimum_role)
        except ValueError as exc:
            raise ValueError("minimum_role must be a supported user role") from exc
        object.__setattr__(self, "minimum_role", role)

        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if self.max_calls_per_run < 1:
            raise ValueError("max_calls_per_run must be at least 1")
        if self.mutating and not self.requires_confirmation:
            raise ValueError("mutating tools must require confirmation")

    def allows(self, role: UserRole) -> bool:
        return _ROLE_RANK[UserRole(role)] >= _ROLE_RANK[self.minimum_role]
