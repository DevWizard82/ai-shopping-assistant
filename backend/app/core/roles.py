"""Minimal user roles used by authorization dependencies."""

from enum import StrEnum

__all__ = ["UserRole"]


class UserRole(StrEnum):
    """The only supported account roles."""

    USER = "user"
    CURATOR = "curator"
    ADMIN = "admin"
