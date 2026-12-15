from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SearchResult, ShoppingSession


class SearchResultRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(
        self,
        result_id: UUID,
        user_id: UUID,
    ) -> SearchResult | None:
        result = await self.session.execute(
            select(SearchResult)
            .join(ShoppingSession, SearchResult.session_id == ShoppingSession.id)
            .where(
                SearchResult.id == result_id,
                ShoppingSession.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_session(
        self,
        session_id: UUID,
        user_id: UUID,
        skip: int = 0,
        limit: int = 50,
    ) -> list[SearchResult]:
        result = await self.session.execute(
            select(SearchResult)
            .join(ShoppingSession, SearchResult.session_id == ShoppingSession.id)
            .where(
                SearchResult.session_id == session_id,
                ShoppingSession.user_id == user_id,
            )
            .order_by(SearchResult.rank.asc().nullslast())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def create(
        self,
        session_id: UUID,
        listing_id: UUID | None = None,
        rank: int | None = None,
        relevance_score: float | None = None,
        notes: str | None = None,
        captured_price: Decimal | None = None,
        captured_currency: str | None = None,
    ) -> SearchResult:
        search_result = SearchResult(
            session_id=session_id,
            listing_id=listing_id,
            rank=rank,
            relevance_score=relevance_score,
            notes=notes,
            captured_price=captured_price,
            captured_currency=captured_currency,
        )

        self.session.add(search_result)
        await self.session.flush()

        return search_result

    async def delete(self, search_result: SearchResult) -> None:
        await self.session.delete(search_result)
        await self.session.flush()
