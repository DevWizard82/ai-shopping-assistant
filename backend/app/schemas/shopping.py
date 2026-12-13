from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import ORMBaseSchema


class ShoppingSessionCreate(ORMBaseSchema):
    query: str = Field(min_length=3, max_length=2000)

    budget_min: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=12,
        decimal_places=2,
    )
    budget_max: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=12,
        decimal_places=2,
    )

    currency: str = Field(default="MAD", min_length=3, max_length=3)
    preferences: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_budget_range(self):
        if (
            self.budget_min is not None
            and self.budget_max is not None
            and self.budget_min > self.budget_max
        ):
            raise ValueError("Minimum budget cannot exceed maximum budget.")

        return self


class ShoppingSessionRead(ORMBaseSchema):
    id: UUID
    user_id: UUID | None
    query: str
    budget_min: Decimal | None
    budget_max: Decimal | None
    currency: str
    preferences: dict
    status: str
    created_at: datetime
    updated_at: datetime
