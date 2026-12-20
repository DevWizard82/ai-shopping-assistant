from datetime import datetime
from uuid import UUID

from pydantic import EmailStr, Field

from app.schemas.common import ORMBaseSchema


class UserCreate(ORMBaseSchema):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)


class UserUpdate(ORMBaseSchema):
    email: EmailStr | None = None
    full_name: str | None = Field(default=None, max_length=150)


class UserRead(ORMBaseSchema):
    id: UUID
    email: EmailStr
    full_name: str | None
    is_active: bool
    role: str
    created_at: datetime
    updated_at: datetime
