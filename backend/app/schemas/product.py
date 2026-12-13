from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.schemas.common import ORMBaseSchema


class ProductBase(ORMBaseSchema):
    name: str = Field(min_length=2, max_length=300)
    brand: str | None = Field(default=None, max_length=150)
    model_number: str | None = Field(default=None, max_length=150)
    category: str | None = Field(default=None, max_length=150)
    description: str | None = None
    attributes: dict = Field(default_factory=dict)


class ProductCreate(ProductBase):
    pass


class ProductUpdate(ORMBaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=300)
    brand: str | None = Field(default=None, max_length=150)
    model_number: str | None = Field(default=None, max_length=150)
    category: str | None = Field(default=None, max_length=150)
    description: str | None = None
    attributes: dict | None = None


class ProductRead(ProductBase):
    id: UUID
    created_at: datetime
    updated_at: datetime
