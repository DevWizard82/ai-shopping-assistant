from datetime import datetime
from uuid import UUID

from app.schemas.common import ORMBaseSchema


class WishlistItemCreate(ORMBaseSchema):
    product_id: UUID


class WishlistItemRead(ORMBaseSchema):
    id: UUID
    user_id: UUID
    product_id: UUID
    created_at: datetime
