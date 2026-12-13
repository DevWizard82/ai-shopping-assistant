from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field

from app.schemas.common import ORMBaseSchema


class ListingBase(ORMBaseSchema):
    product_id: UUID
    retailer_id: UUID

    external_id: str | None = None
    title: str = Field(min_length=2, max_length=500)
    url: str = Field(max_length=1000)

    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="MAD", min_length=3, max_length=3)

    seller_name: str | None = None
    availability: str = "unknown"
    condition: str = "new"


class ListingCreate(ListingBase):
    pass


class ListingUpdate(ORMBaseSchema):
    title: str | None = Field(default=None, min_length=2, max_length=500)
    url: str | None = Field(default=None, max_length=1000)
    price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    seller_name: str | None = None
    availability: str | None = None
    condition: str | None = None


class ListingRead(ListingBase):
    id: UUID
    last_checked_at: datetime | None
    created_at: datetime
    updated_at: datetime
