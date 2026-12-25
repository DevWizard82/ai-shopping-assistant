"""Explicit domain-to-schema mappers for deterministic pricing results."""

from __future__ import annotations

from app.domain.pricing import DealEvaluation, Offer, OfferComparison, PriceStatistics
from app.schemas.pricing_intelligence import (
    ComparisonPolicyRead,
    DealEvaluationPolicyRead,
    DealEvaluationRead,
    DealEvidenceRead,
    DealWarningRead,
    ExcludedObservationsRead,
    HistoricalEvidenceRead,
    MarketEvidenceRead,
    MoneyRead,
    OfferComparisonRead,
    OfferExclusionRead,
    OfferSummaryRead,
    PriceStatisticsRead,
    RankedOfferRead,
    StatisticsPolicyRead,
)
from app.services.pricing_intelligence import (
    DealEvaluationResult,
    OfferComparisonResult,
    PriceStatisticsResult,
)


def _money(value) -> MoneyRead | None:
    if value is None:
        return None
    return MoneyRead(amount=str(value.amount), currency=value.currency)


def _optional_decimal(value) -> str | None:
    return None if value is None else str(value)


def _offer(offer: Offer) -> OfferSummaryRead:
    return OfferSummaryRead(
        offer_key=offer.offer_key,
        product_id=offer.product_id,
        listing_id=offer.listing_id,
        retailer_id=offer.retailer_id,
        price=_money(offer.price),
        observed_at=offer.observed_at,
        source=offer.source,
        availability=offer.availability,
        condition=offer.condition,
    )


def price_statistics_to_read(result: PriceStatisticsResult) -> PriceStatisticsRead:
    statistics: PriceStatistics = result.statistics
    policy = result.policy
    excluded = statistics.excluded
    return PriceStatisticsRead(
        product_id=result.product_id,
        currency=statistics.currency,
        raw_observation_count=statistics.raw_observation_count,
        eligible_observation_count=statistics.eligible_observation_count,
        excluded=ExcludedObservationsRead(
            future=excluded.future,
            before_window=excluded.before_window,
            at_or_after_window=excluded.at_or_after_window,
            legacy=excluded.legacy,
            duplicate=excluded.duplicate,
            total=excluded.total,
        ),
        minimum=_money(statistics.minimum),
        maximum=_money(statistics.maximum),
        mean=_money(statistics.mean),
        median=_money(statistics.median),
        latest=_money(statistics.latest),
        price_range=_money(statistics.price_range),
        standard_deviation=_money(statistics.standard_deviation),
        percentage_difference_from_mean=_optional_decimal(
            statistics.percentage_difference_from_mean
        ),
        confidence=statistics.confidence.value,
        latest_observed_at=statistics.latest_observed_at,
        latest_age_seconds=(
            statistics.latest_age.total_seconds()
            if statistics.latest_age is not None
            else None
        ),
        is_stale=statistics.is_stale,
        as_of=statistics.as_of,
        window_from=statistics.window_from,
        window_to=statistics.window_to,
        policy=StatisticsPolicyRead(
            as_of=policy.as_of,
            window_from=policy.window_from,
            window_to=policy.window_to,
            max_age_seconds=(
                policy.max_age.total_seconds() if policy.max_age is not None else None
            ),
            min_limited=policy.min_limited,
            min_sufficient=policy.min_sufficient,
            include_legacy=policy.include_legacy,
            result_scale=policy.result_scale,
            percentage_scale=policy.percentage_scale,
            volatility_scale=policy.volatility_scale,
        ),
        limitations=list(result.limitations),
    )


def offer_comparison_to_read(result: OfferComparisonResult) -> OfferComparisonRead:
    comparison: OfferComparison = result.comparison
    policy = result.policy
    return OfferComparisonRead(
        product_id=result.product_id,
        target_currency=comparison.target_currency,
        as_of=comparison.as_of,
        has_comparable=comparison.has_comparable,
        comparable=[
            RankedOfferRead(
                rank=item.rank,
                offer=_offer(item.offer),
                exact_comparison_price=_money(item.exact_comparison_price),
                comparison_price=_money(item.comparison_price),
                observation_age_seconds=item.observation_age.total_seconds(),
            )
            for item in comparison.comparable
        ],
        excluded=[
            OfferExclusionRead(
                offer_key=item.offer_key,
                reason=item.reason.value,
                detail=item.detail,
            )
            for item in comparison.excluded
        ],
        policy=ComparisonPolicyRead(
            target_product_id=policy.target_product_id,
            target_currency=policy.target_currency,
            as_of=policy.as_of,
            max_observation_age_seconds=policy.max_observation_age.total_seconds(),
            allowed_conditions=sorted(policy.allowed_conditions),
            allowed_availability=sorted(policy.allowed_availability),
            approved_equivalent_product_ids=sorted(
                policy.approved_equivalent_product_ids, key=str
            ),
            comparison_scale=policy.comparison_scale,
            rounding_mode=policy.rounding_mode,
            fx_freshness_max_age_seconds=policy.fx_freshness.max_age.total_seconds(),
        ),
        limitations=list(result.limitations),
    )


def deal_evaluation_to_read(result: DealEvaluationResult) -> DealEvaluationRead:
    evaluation: DealEvaluation = result.evaluation
    policy = evaluation.policy
    historical = evaluation.evidence.historical
    market = evaluation.evidence.market
    return DealEvaluationRead(
        product_id=result.product_id,
        listing_id=result.listing_id,
        verdict=evaluation.verdict.value,
        target_offer=_offer(result.target),
        evidence=DealEvidenceRead(
            historical=HistoricalEvidenceRead(
                available=historical.available,
                reason=historical.reason,
                benchmark=_money(historical.benchmark),
                mean=_money(historical.mean),
                median=_money(historical.median),
                discount_vs_median=_optional_decimal(
                    historical.discount_vs_median
                ),
                discount_vs_mean=_optional_decimal(historical.discount_vs_mean),
                observation_count=historical.observation_count,
                confidence=(
                    historical.confidence.value
                    if historical.confidence is not None
                    else None
                ),
                is_stale=historical.is_stale,
                verdict=(
                    historical.verdict.value
                    if historical.verdict is not None
                    else None
                ),
            ),
            market=MarketEvidenceRead(
                available=market.available,
                reason=market.reason,
                target_price=_money(market.target_price),
                cheapest=_money(market.cheapest),
                median=_money(market.median),
                discount_vs_cheapest=_optional_decimal(
                    market.discount_vs_cheapest
                ),
                offer_count=market.offer_count,
                fx_snapshots=[
                    snapshot.to_dict() for snapshot in market.fx_snapshots
                ],
                verdict=market.verdict.value if market.verdict is not None else None,
            ),
            warnings=[
                DealWarningRead(code=warning.code.value, detail=warning.detail)
                for warning in evaluation.evidence.warnings
            ],
        ),
        as_of=evaluation.as_of,
        policy=DealEvaluationPolicyRead(
            as_of=policy.as_of,
            excellent_threshold=str(policy.excellent_threshold),
            good_threshold=str(policy.good_threshold),
            fair_threshold=str(policy.fair_threshold),
            minimum_history_confidence=policy.minimum_history_confidence.value,
            min_market_offers=policy.min_market_offers,
            allow_stale_history=policy.allow_stale_history,
            percentage_scale=policy.percentage_scale,
        ),
        limitations=list(result.limitations),
    )
