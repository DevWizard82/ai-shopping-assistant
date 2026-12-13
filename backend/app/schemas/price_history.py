from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field

from app.schemas.common import ORMBaseSchema


class PriceHistoryCreate(ORMBaseSchema):
    listing_id: UUID
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)


class PriceHistoryRead(ORMBaseSchema):
    id: UUID
    listing_id: UUID
    price: Decimal
    currency: str
    recorded_at: datetime
