from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.money import Money
from app.domain.pricing import PriceSource, build_observation_key
from app.models import PriceHistory, Product, ProductListing, Retailer


class PriceHistoryRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(
        self,
        history_id: UUID,
    ) -> PriceHistory | None:
        result = await self.session.execute(
            select(PriceHistory).where(PriceHistory.id == history_id)
        )
        return result.scalar_one_or_none()

    async def get_by_listing(
        self,
        listing_id: UUID,
        skip: int = 0,
        limit: int = 50,
        *,
        from_at: datetime | None = None,
        to_at: datetime | None = None,
    ) -> list[PriceHistory]:
        if skip < 0:
            raise ValueError("skip must be non-negative")
        if limit < 1:
            raise ValueError("limit must be positive")
        for name, value in (("from", from_at), ("to", to_at)):
            if value is not None:
                if not isinstance(value, datetime):
                    raise TypeError(f"{name} must be a datetime or None")
                if value.tzinfo is None or value.utcoffset() is None:
                    raise ValueError(f"{name} must be timezone-aware")
        if from_at is not None and to_at is not None and from_at > to_at:
            raise ValueError("from must not be after to")

        statement = select(PriceHistory).where(
            PriceHistory.listing_reference == listing_id
        )
        if from_at is not None:
            statement = statement.where(PriceHistory.observed_at >= from_at)
        if to_at is not None:
            statement = statement.where(PriceHistory.observed_at <= to_at)

        result = await self.session.execute(
            statement.order_by(
                PriceHistory.observed_at.desc(),
                PriceHistory.recorded_at.desc(),
                PriceHistory.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_by_product(
        self,
        product_id: UUID,
        skip: int = 0,
        limit: int = 500,
    ) -> list[PriceHistory]:
        if skip < 0:
            raise ValueError("skip must be non-negative")
        if limit < 1:
            raise ValueError("limit must be positive")

        result = await self.session.execute(
            select(PriceHistory)
            .where(PriceHistory.product_id == product_id)
            .order_by(
                PriceHistory.observed_at.desc(),
                PriceHistory.recorded_at.desc(),
                PriceHistory.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def create_observation(
        self,
        listing: ProductListing,
        *,
        price: Decimal,
        currency: str,
        observed_at: datetime,
        source_kind: PriceSource,
        source_reference: str | None = None,
        retailer_observation_id: UUID | None = None,
        availability: str | None = None,
        condition: str | None = None,
    ) -> PriceHistory:
        """Persist one attributable observation, idempotently by its key."""

        if not isinstance(listing, ProductListing):
            raise TypeError("listing must be a ProductListing")
        if not isinstance(observed_at, datetime):
            raise TypeError("observed_at must be a datetime")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("observed_at must be timezone-aware")
        if not isinstance(source_kind, PriceSource):
            raise TypeError("source_kind must be a PriceSource")
        if source_reference is not None:
            if not isinstance(source_reference, str) or not source_reference.strip():
                raise ValueError("source_reference must be a non-empty string or None")
            source_reference = source_reference.strip()
        if retailer_observation_id is not None and not isinstance(
            retailer_observation_id, UUID
        ):
            raise TypeError("retailer_observation_id must be a UUID or None")

        if not isinstance(currency, str):
            raise TypeError("currency must be a string")
        money = Money(price, currency.strip().upper())
        key = build_observation_key(
            listing_id=listing.id,
            observed_at=observed_at,
            price=money.amount,
            currency=money.currency,
            source_kind=source_kind,
            source_reference=source_reference,
        )
        existing = await self.session.scalar(
            select(PriceHistory).where(PriceHistory.observation_key == key)
        )
        if existing is not None:
            return existing

        product = await self.session.get(Product, listing.product_id)
        retailer = await self.session.get(Retailer, listing.retailer_id)

        observation = PriceHistory(
            listing_id=listing.id,
            listing_reference=listing.id,
            price=money.amount,
            currency=money.currency,
            observed_at=observed_at,
            source_kind=source_kind.value,
            source_reference=source_reference,
            retailer_observation_id=retailer_observation_id,
            availability=availability
            if availability is not None
            else listing.availability,
            condition=condition if condition is not None else listing.condition,
            observation_key=key,
            product_id=listing.product_id,
            retailer_id=listing.retailer_id,
            product_name=product.name if product is not None else None,
            retailer_name=retailer.name if retailer is not None else None,
            listing_title=listing.title,
            listing_url=listing.url,
        )
        self.session.add(observation)
        await self.session.flush()
        return observation

    async def delete(self, history: PriceHistory) -> None:
        await self.session.delete(history)
        await self.session.flush()
