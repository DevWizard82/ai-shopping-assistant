from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DealNotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    listing_id: UUID | None
    product_name: str
    listing_title: str
    retailer_name: str | None
    listing_url: str
    previous_price: Decimal
    current_price: Decimal
    currency: str
    is_read: bool
    created_at: datetime


class DealNotificationListRead(BaseModel):
    items: list[DealNotificationRead]
    total: int
    unread_count: int
    skip: int
    limit: int


class DealNotificationUnreadCountRead(BaseModel):
    unread_count: int


class DealNotificationMarkReadRead(BaseModel):
    updated_count: int
