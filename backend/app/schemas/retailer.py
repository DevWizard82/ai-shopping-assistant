from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.schemas.common import ORMBaseSchema


class RetailerBase(ORMBaseSchema):
    name: str = Field(min_length=2, max_length=150)
    website_url: str | None = Field(default=None, max_length=500)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    is_active: bool = True


class RetailerCreate(RetailerBase):
    pass


class RetailerUpdate(ORMBaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    website_url: str | None = Field(default=None, max_length=500)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    is_active: bool | None = None


class RetailerRead(RetailerBase):
    id: UUID
    created_at: datetime
    updated_at: datetime
