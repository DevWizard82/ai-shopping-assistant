from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.schemas.common import ORMBaseSchema


class ShippingProfileCreate(ORMBaseSchema):
    country_code: str = Field(default="MA", min_length=2, max_length=2)
    city: str = Field(min_length=2, max_length=150)
    postal_code: str | None = Field(default=None, max_length=20)
    preferred_currency: str = Field(
        default="MAD",
        min_length=3,
        max_length=3,
    )
    is_default: bool = False


class ShippingProfileUpdate(ORMBaseSchema):
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    city: str | None = Field(default=None, min_length=2, max_length=150)
    postal_code: str | None = Field(default=None, max_length=20)
    preferred_currency: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
    )
    is_default: bool | None = None


class ShippingProfileRead(ORMBaseSchema):
    id: UUID
    user_id: UUID
    country_code: str
    city: str
    postal_code: str | None
    preferred_currency: str
    is_default: bool
    created_at: datetime
    updated_at: datetime
