"""Thin application service over deterministic pricing domain primitives.

The service only resolves persisted data into domain value objects and calls
``calculate_price_statistics``, ``compare_offers`` and ``evaluate_deal``. It
never recalculates, rounds, converts currencies or persists results.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.domain.money import Money
from app.domain.pricing import (
    ComparisonPolicy,
    DealEvaluation,
    DealEvaluationPolicy,
    MixedCurrencyError,
    Offer,
    OfferComparison,
    PriceObservation,
    PriceStatistics,
    StatisticsPolicy,
    calculate_price_statistics,
    compare_offers,
    evaluate_deal,
)
from app.fx import FreshnessPolicy
from app.models import PriceHistory, ProductListing
from app.repositories import (
    ListingRepository,
    PriceHistoryRepository,
    ProductRepository,
)

PRICE_HISTORY_LIMIT = 500
MAX_OFFERS = 100
MAX_OBSERVATION_AGE = timedelta(days=30)
STATISTICS_MAX_AGE = timedelta(days=30)
FX_FRESHNESS_MAX_AGE = timedelta(days=1)
DEFAULT_TARGET_CURRENCY = "MAD"
ALLOWED_CONDITIONS = frozenset({"new"})
ALLOWED_AVAILABILITY = frozenset({"in_stock"})
MAX_WINDOW_DAYS = 3650

LISTING_PRICE_ONLY = "listing_prices_only_not_final_purchase_cost"
MULTIPLE_CURRENCIES = "multiple_currencies_excluded_without_fx_conversion"
HISTORY_TRUNCATED = "price_history_truncated"
OFFERS_TRUNCATED = "offers_truncated"
NO_OFFERS = "no_offers"
THRESHOLD_VERDICT = "verdict_is_threshold_based_not_a_guarantee"
MIXED_HISTORY_UNAVAILABLE = "mixed_currency_price_history_not_aggregated"


@dataclass(frozen=True, slots=True)
class PriceStatisticsResult:
    product_id: UUID
    statistics: PriceStatistics
    policy: StatisticsPolicy
    limitations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OfferComparisonResult:
    product_id: UUID
    comparison: OfferComparison
    policy: ComparisonPolicy
    limitations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DealEvaluationResult:
    product_id: UUID
    listing_id: UUID
    target: Offer
    evaluation: DealEvaluation
    limitations: tuple[str, ...] = ()


def _utc(value: datetime) -> datetime:
    """SQLite test databases return naive timestamps; stored values are UTC."""

    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _dedupe(items: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(items))


def _offer_from_listing(listing: ProductListing) -> Offer:
    observed_at = listing.last_checked_at or listing.updated_at
    if observed_at is None:
        raise ValueError("listing has no observation timestamp")
    return Offer(
        offer_key=str(listing.id),
        product_id=listing.product_id,
        listing_id=listing.id,
        retailer_id=listing.retailer_id,
        price=Money(listing.price, listing.currency.strip().upper()),
        observed_at=_utc(observed_at),
        source="product_listing",
        availability=listing.availability,
        condition=listing.condition,
    )


def _observation_from_history(row: PriceHistory) -> PriceObservation:
    observed_at = _utc(row.observed_at)
    recorded_at = _utc(row.recorded_at) if row.recorded_at is not None else observed_at
    return PriceObservation(
        listing_reference=row.listing_reference,
        observation_key=row.observation_key,
        amount=Money(row.price, row.currency.strip().upper()),
        observed_at=observed_at,
        recorded_at=recorded_at,
        source_kind=row.source_kind,
        availability=row.availability,
        condition=row.condition,
    )


class PricingIntelligenceService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        clock: Callable[[], datetime] | None = None,
    ):
        self.session = session
        self.clock = clock or (lambda: datetime.now(UTC))
        self.products = ProductRepository(session)
        self.listings = ListingRepository(session)
        self.price_history = PriceHistoryRepository(session)

    async def _require_product(self, product_id: UUID) -> None:
        if await self.products.get_by_id(product_id) is None:
            raise NotFoundError("Product not found")

    async def _load_listings(self, product_id: UUID) -> tuple[list[ProductListing], bool]:
        rows = await self.listings.get_offers_by_product(
            product_id,
            skip=0,
            limit=MAX_OFFERS + 1,
        )
        listings = [listing for listing, _retailer in rows]
        if len(listings) > MAX_OFFERS:
            return listings[:MAX_OFFERS], True
        return listings, False

    async def get_price_statistics(
        self,
        product_id: UUID,
        *,
        window_days: int | None = None,
    ) -> PriceStatisticsResult:
        if window_days is not None and (
            isinstance(window_days, bool)
            or not isinstance(window_days, int)
            or window_days < 1
            or window_days > MAX_WINDOW_DAYS
        ):
            raise ValueError("window_days is out of range")

        await self._require_product(product_id)
        now = _utc(self.clock())
        rows = await self.price_history.get_by_product(
            product_id,
            limit=PRICE_HISTORY_LIMIT + 1,
        )
        limitations: list[str] = []
        if len(rows) > PRICE_HISTORY_LIMIT:
            rows = rows[:PRICE_HISTORY_LIMIT]
            limitations.append(HISTORY_TRUNCATED)

        policy = StatisticsPolicy(
            as_of=now,
            window_from=(
                now - timedelta(days=window_days) if window_days is not None else None
            ),
            max_age=STATISTICS_MAX_AGE,
        )
        statistics = calculate_price_statistics(
            tuple(_observation_from_history(row) for row in rows),
            policy,
        )
        return PriceStatisticsResult(
            product_id=product_id,
            statistics=statistics,
            policy=policy,
            limitations=_dedupe([*limitations, LISTING_PRICE_ONLY]),
        )

    async def compare_product_offers(
        self,
        product_id: UUID,
        *,
        target_currency: str | None = None,
    ) -> OfferComparisonResult:
        await self._require_product(product_id)
        now = _utc(self.clock())
        listings, truncated = await self._load_listings(product_id)
        offers = [_offer_from_listing(listing) for listing in listings]
        limitations: list[str] = []

        if truncated:
            limitations.append(OFFERS_TRUNCATED)

        currencies = Counter(offer.price.currency for offer in offers)
        if target_currency is not None:
            resolved_currency = Money(0, target_currency.strip().upper()).currency
        elif currencies:
            resolved_currency = min(
                currencies.items(),
                key=lambda item: (-item[1], item[0]),
            )[0]
        else:
            resolved_currency = DEFAULT_TARGET_CURRENCY
            limitations.append(NO_OFFERS)

        if any(currency != resolved_currency for currency in currencies):
            limitations.append(MULTIPLE_CURRENCIES)

        policy = ComparisonPolicy(
            target_product_id=product_id,
            target_currency=resolved_currency,
            as_of=now,
            max_observation_age=MAX_OBSERVATION_AGE,
            allowed_conditions=ALLOWED_CONDITIONS,
            allowed_availability=ALLOWED_AVAILABILITY,
            fx_freshness=FreshnessPolicy(FX_FRESHNESS_MAX_AGE),
            approved_equivalent_product_ids=frozenset(),
        )
        comparison = compare_offers(offers, policy)
        limitations.append(LISTING_PRICE_ONLY)
        return OfferComparisonResult(
            product_id=product_id,
            comparison=comparison,
            policy=policy,
            limitations=_dedupe(limitations),
        )

    async def evaluate_product_deal(self, listing_id: UUID) -> DealEvaluationResult:
        listing = await self.listings.get_by_id(listing_id)
        if listing is None:
            raise NotFoundError("Product listing not found")
        await self._require_product(listing.product_id)
        now = _utc(self.clock())
        target = _offer_from_listing(listing)

        limitations: list[str] = []
        try:
            statistics_result = await self.get_price_statistics(listing.product_id)
            statistics = statistics_result.statistics
            limitations.extend(statistics_result.limitations)
        except MixedCurrencyError:
            statistics = None
            limitations.append(MIXED_HISTORY_UNAVAILABLE)

        comparison_result = await self.compare_product_offers(
            listing.product_id,
            target_currency=target.price.currency,
        )
        policy = DealEvaluationPolicy(as_of=now)
        evaluation = evaluate_deal(
            target,
            statistics=statistics,
            comparison=comparison_result.comparison,
            policy=policy,
        )
        limitations.extend(comparison_result.limitations)
        limitations.extend([LISTING_PRICE_ONLY, THRESHOLD_VERDICT])
        return DealEvaluationResult(
            product_id=listing.product_id,
            listing_id=listing.id,
            target=target,
            evaluation=evaluation,
            limitations=_dedupe(limitations),
        )
