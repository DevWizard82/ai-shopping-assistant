from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field, field_validator

from app.schemas.common import ORMBaseSchema


class PriceHistoryCreate(ORMBaseSchema):
    listing_id: UUID
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")

    @field_validator("currency")
    @classmethod
    def _uppercase_currency(cls, value: str) -> str:
        return value.upper()


class PriceHistoryRead(ORMBaseSchema):
    id: UUID
    listing_id: UUID | None
    listing_reference: UUID
    price: Decimal
    currency: str
    observed_at: datetime
    recorded_at: datetime
    source_kind: str
    source_reference: str | None
    retailer_observation_id: UUID | None
    availability: str | None
    condition: str | None
    observation_key: str
    product_id: UUID | None
    retailer_id: UUID | None
    product_name: str | None
    retailer_name: str | None
    listing_title: str | None
    listing_url: str | None
