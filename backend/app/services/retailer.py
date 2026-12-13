from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models import Retailer
from app.repositories import RetailerRepository
from app.schemas.retailer import RetailerCreate, RetailerUpdate


class RetailerService:
    def __init__(self, session: AsyncSession):
        self.repository = RetailerRepository(session)
        self.session = session

    async def get_retailer(self, retailer_id: UUID) -> Retailer:
        retailer = await self.repository.get_by_id(retailer_id)
        if retailer is None:
            raise NotFoundError("Retailer not found")
        return retailer

    async def get_retailers(
        self,
        skip: int = 0,
        limit: int = 20,
        active_only: bool = True,
    ) -> dict:
        retailers = await self.repository.get_all(
            skip=skip,
            limit=limit,
            active_only=active_only,
        )
        total = await self.repository.count(active_only=active_only)
        return {
            "items": retailers,
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    async def create_retailer(self, data: RetailerCreate) -> Retailer:
        try:
            retailer = await self.repository.create(data)
            await self.session.commit()
            await self.session.refresh(retailer)
            return retailer
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A retailer with this name already exists.") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def update_retailer(
        self,
        retailer_id: UUID,
        data: RetailerUpdate,
    ) -> Retailer:
        try:
            retailer = await self.get_retailer(retailer_id)
            updated = await self.repository.update(retailer, data)
            await self.session.commit()
            await self.session.refresh(updated)
            return updated
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A retailer with this name already exists.") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def delete_retailer(self, retailer_id: UUID) -> None:
        try:
            retailer = await self.get_retailer(retailer_id)
            await self.repository.delete(retailer)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                "Cannot delete a retailer that still has product listings."
            ) from exc
        except Exception:
            await self.session.rollback()
            raise
