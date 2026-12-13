from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models import SearchResult
from app.repositories import (
    ListingRepository,
    SearchResultRepository,
    ShoppingSessionRepository,
)


class SearchResultService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = SearchResultRepository(session)
        self.sessions = ShoppingSessionRepository(session)
        self.listings = ListingRepository(session)

    async def get_result(self, result_id: UUID) -> SearchResult:
        result = await self.repository.get_by_id(result_id)

        if result is None:
            raise NotFoundError("Search result not found")

        return result

    async def get_session_results(self, session_id: UUID) -> list:
        if await self.sessions.get_by_id(session_id) is None:
            raise NotFoundError("Shopping session not found")

        return await self.repository.get_by_session(session_id)

    async def create_result(
        self,
        session_id: UUID,
        listing_id: UUID | None,
        rank: int,
        relevance_score: float | None = None,
        notes: str | None = None,
        captured_price: Decimal | None = None,
        captured_currency: str | None = None,
    ) -> SearchResult:
        try:
            if await self.sessions.get_by_id(session_id) is None:
                raise NotFoundError("Shopping session not found")

            if (
                listing_id is not None
                and await self.listings.get_by_id(listing_id) is None
            ):
                raise NotFoundError("Product listing not found")

            result = await self.repository.create(
                session_id=session_id,
                listing_id=listing_id,
                rank=rank,
                relevance_score=relevance_score,
                notes=notes,
                captured_price=captured_price,
                captured_currency=captured_currency,
            )
            await self.session.commit()
            await self.session.refresh(result)
            return result
        except Exception:
            await self.session.rollback()
            raise

    async def delete_result(self, result_id: UUID) -> None:
        try:
            result = await self.get_result(result_id)
            await self.repository.delete(result)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
