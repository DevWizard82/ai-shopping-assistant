from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Retailer
from app.schemas.retailer import RetailerCreate, RetailerUpdate


class RetailerRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, retailer_id: UUID) -> Retailer | None:
        result = await self.session.execute(
            select(Retailer).where(Retailer.id == retailer_id)
        )
        return result.scalar_one_or_none()

    async def get_by_name(self, name: str) -> Retailer | None:
        result = await self.session.execute(
            select(Retailer).where(func.lower(Retailer.name) == name.strip().lower())
        )
        return result.scalar_one_or_none()

    async def get_all(
        self,
        skip: int = 0,
        limit: int = 20,
        active_only: bool = True,
    ) -> list[Retailer]:
        statement = select(Retailer)

        if active_only:
            statement = statement.where(Retailer.is_active.is_(True))

        result = await self.session.execute(
            statement.order_by(Retailer.name.asc()).offset(skip).limit(limit)
        )
        return list(result.scalars().all())

    async def count(self, active_only: bool = True) -> int:
        statement = select(func.count()).select_from(Retailer)

        if active_only:
            statement = statement.where(Retailer.is_active.is_(True))

        result = await self.session.execute(statement)
        return result.scalar_one()

    async def create(self, retailer_data: RetailerCreate) -> Retailer:
        retailer = Retailer(**retailer_data.model_dump())

        self.session.add(retailer)
        await self.session.flush()

        return retailer

    async def update(
        self,
        retailer: Retailer,
        retailer_data: RetailerUpdate,
    ) -> Retailer:
        update_data = retailer_data.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            setattr(retailer, field, value)

        await self.session.flush()

        return retailer

    async def delete(self, retailer: Retailer) -> None:
        await self.session.delete(retailer)
        await self.session.flush()
