from decimal import Decimal
from uuid import UUID

from pydantic import Field

from app.schemas.common import ORMBaseSchema


class SearchResultCreate(ORMBaseSchema):
    session_id: UUID
    listing_id: UUID | None = None
    rank: int = Field(ge=1)
    relevance_score: float | None = Field(default=None, ge=0, le=1)
    notes: str | None = None
    captured_price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=12,
        decimal_places=2,
    )
    captured_currency: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
    )


class SearchResultRead(ORMBaseSchema):
    id: UUID
    session_id: UUID
    listing_id: UUID | None
    rank: int
    relevance_score: float | None
    notes: str | None
    captured_price: Decimal | None
    captured_currency: str | None
