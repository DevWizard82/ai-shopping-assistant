from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import EmailStr, Field

from app.schemas.common import ORMBaseSchema

UserRole = Literal["user", "admin"]


class UserCreate(ORMBaseSchema):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)
    role: UserRole = "user"


class UserUpdate(ORMBaseSchema):
    email: EmailStr | None = None
    full_name: str | None = Field(default=None, max_length=150)


class UserRead(ORMBaseSchema):
    id: UUID
    email: EmailStr
    full_name: str | None
    role: UserRole = "user"
    is_active: bool
    created_at: datetime
    updated_at: datetime
