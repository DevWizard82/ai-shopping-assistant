from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.keys import (
    RETAILER_LIST_PREFIX,
    RETAILER_LIST_TTL_SECONDS,
    retailer_list,
)
from app.cache.service import CacheService, NullCache
from app.core.exceptions import ConflictError, NotFoundError
from app.models import Retailer
from app.repositories import RetailerRepository
from app.schemas.retailer import RetailerCreate, RetailerRead, RetailerUpdate


class RetailerService:
    def __init__(self, session: AsyncSession, cache: CacheService | None = None):
        self.repository = RetailerRepository(session)
        self.session = session
        self.cache = cache or NullCache()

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
    ) -> dict[str, Any]:
        key = retailer_list(skip=skip, limit=limit, active_only=active_only)
        cached = await self.cache.get(key)

        if cached is not None:
            return {
                "items": [
                    RetailerRead.model_validate(item) for item in cached["items"]
                ],
                "total": cached["total"],
                "skip": cached["skip"],
                "limit": cached["limit"],
            }

        retailers = await self.repository.get_all(
            skip=skip,
            limit=limit,
            active_only=active_only,
        )
        total = await self.repository.count(active_only=active_only)
        items = [RetailerRead.model_validate(retailer) for retailer in retailers]

        await self.cache.set(
            key,
            {
                "items": [item.model_dump(mode="json") for item in items],
                "total": total,
                "skip": skip,
                "limit": limit,
            },
            ttl=RETAILER_LIST_TTL_SECONDS,
        )

        return {
            "items": items,
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    async def create_retailer(self, data: RetailerCreate) -> Retailer:
        try:
            retailer = await self.repository.create(data)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A retailer with this name already exists.") from exc
        except Exception:
            await self.session.rollback()
            raise

        await self.cache.delete_prefix(RETAILER_LIST_PREFIX)
        await self.session.refresh(retailer)
        return retailer

    async def update_retailer(
        self,
        retailer_id: UUID,
        data: RetailerUpdate,
    ) -> Retailer:
        retailer = await self.get_retailer(retailer_id)

        try:
            updated = await self.repository.update(retailer, data)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("A retailer with this name already exists.") from exc
        except Exception:
            await self.session.rollback()
            raise

        await self.cache.delete_prefix(RETAILER_LIST_PREFIX)
        await self.session.refresh(updated)
        return updated

    async def delete_retailer(self, retailer_id: UUID) -> None:
        retailer = await self.get_retailer(retailer_id)

        try:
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

        await self.cache.delete_prefix(RETAILER_LIST_PREFIX)
