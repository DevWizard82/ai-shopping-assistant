"""Typed, JSON-safe read models for deterministic pricing intelligence."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PricingModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MoneyRead(PricingModel):
    amount: str
    currency: str


class ExcludedObservationsRead(PricingModel):
    future: int
    before_window: int
    at_or_after_window: int
    legacy: int
    duplicate: int
    total: int


class StatisticsPolicyRead(PricingModel):
    as_of: datetime
    window_from: datetime | None
    window_to: datetime | None
    max_age_seconds: float | None
    min_limited: int
    min_sufficient: int
    include_legacy: bool
    result_scale: int
    percentage_scale: int
    volatility_scale: int


class PriceStatisticsRead(PricingModel):
    product_id: UUID
    currency: str | None
    raw_observation_count: int
    eligible_observation_count: int
    excluded: ExcludedObservationsRead
    minimum: MoneyRead | None
    maximum: MoneyRead | None
    mean: MoneyRead | None
    median: MoneyRead | None
    latest: MoneyRead | None
    price_range: MoneyRead | None
    standard_deviation: MoneyRead | None
    percentage_difference_from_mean: str | None
    confidence: str
    latest_observed_at: datetime | None
    latest_age_seconds: float | None
    is_stale: bool
    as_of: datetime
    window_from: datetime | None
    window_to: datetime | None
    policy: StatisticsPolicyRead
    limitations: list[str]


class ComparisonPolicyRead(PricingModel):
    target_product_id: UUID
    target_currency: str
    as_of: datetime
    max_observation_age_seconds: float
    allowed_conditions: list[str]
    allowed_availability: list[str]
    approved_equivalent_product_ids: list[UUID]
    comparison_scale: int
    rounding_mode: str
    fx_freshness_max_age_seconds: float
    fx_conversion_enabled: bool = False


class OfferSummaryRead(PricingModel):
    offer_key: str
    product_id: UUID
    listing_id: UUID
    retailer_id: UUID
    price: MoneyRead
    observed_at: datetime
    source: str
    availability: str | None
    condition: str | None


class RankedOfferRead(PricingModel):
    rank: int
    offer: OfferSummaryRead
    exact_comparison_price: MoneyRead
    comparison_price: MoneyRead
    observation_age_seconds: float


class OfferExclusionRead(PricingModel):
    offer_key: str
    reason: str
    detail: str


class OfferComparisonRead(PricingModel):
    product_id: UUID
    target_currency: str
    as_of: datetime
    has_comparable: bool
    comparable: list[RankedOfferRead]
    excluded: list[OfferExclusionRead]
    policy: ComparisonPolicyRead
    limitations: list[str]


class HistoricalEvidenceRead(PricingModel):
    available: bool
    reason: str | None
    benchmark: MoneyRead | None
    mean: MoneyRead | None
    median: MoneyRead | None
    discount_vs_median: str | None
    discount_vs_mean: str | None
    observation_count: int
    confidence: str | None
    is_stale: bool | None
    verdict: str | None


class MarketEvidenceRead(PricingModel):
    available: bool
    reason: str | None
    target_price: MoneyRead | None
    cheapest: MoneyRead | None
    median: MoneyRead | None
    discount_vs_cheapest: str | None
    offer_count: int
    fx_snapshots: list[dict]
    verdict: str | None


class DealWarningRead(PricingModel):
    code: str
    detail: str


class DealEvidenceRead(PricingModel):
    historical: HistoricalEvidenceRead
    market: MarketEvidenceRead
    warnings: list[DealWarningRead]


class DealEvaluationPolicyRead(PricingModel):
    as_of: datetime
    excellent_threshold: str
    good_threshold: str
    fair_threshold: str
    minimum_history_confidence: str
    min_market_offers: int
    allow_stale_history: bool
    percentage_scale: int


class DealEvaluationRead(PricingModel):
    product_id: UUID
    listing_id: UUID
    verdict: str
    target_offer: OfferSummaryRead
    evidence: DealEvidenceRead
    as_of: datetime
    policy: DealEvaluationPolicyRead
    limitations: list[str]
