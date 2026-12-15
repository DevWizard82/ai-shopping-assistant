from decimal import Decimal
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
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

    async def _get_owned_session(
        self,
        session_id: UUID,
        user_id: UUID,
    ):
        shopping_session = await self.sessions.get_by_id(session_id)

        if shopping_session is None or shopping_session.user_id != user_id:
            raise NotFoundError("Shopping session not found")

        return shopping_session

    async def get_result(self, result_id: UUID, user_id: UUID) -> SearchResult:
        result = await self.repository.get_by_id(result_id, user_id)

        if result is None:
            raise NotFoundError("Search result not found")

        return result

    async def get_session_results(self, session_id: UUID, user_id: UUID) -> list:
        await self._get_owned_session(session_id, user_id)
        return await self.repository.get_by_session(session_id, user_id)

    async def create_result(
        self,
        session_id: UUID,
        user_id: UUID,
        listing_id: UUID | None,
        rank: int,
        relevance_score: float | None = None,
        notes: str | None = None,
        captured_price: Decimal | None = None,
        captured_currency: str | None = None,
    ) -> SearchResult:
        try:
            await self._get_owned_session(session_id, user_id)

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
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                "This listing is already attached to this search session."
            ) from exc
        except Exception:
            await self.session.rollback()
            raise

    async def delete_result(self, result_id: UUID, user_id: UUID) -> None:
        try:
            result = await self.get_result(result_id, user_id)
            await self.repository.delete(result)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
