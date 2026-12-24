"""Deterministic, explainable deal evaluation from history and market offers.

No opaque score is produced: each benchmark produces its own discount and
verdict, and the overall verdict is the most conservative available one.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from enum import StrEnum

from app.domain.money import Money
from app.domain.pricing.comparison import Offer, OfferComparison
from app.domain.pricing.statistics import Confidence, PriceStatistics
from app.fx.snapshot import ExchangeRateSnapshot


class DealVerdict(StrEnum):
    EXCELLENT_VALUE = "excellent_value"
    GOOD_VALUE = "good_value"
    FAIR_VALUE = "fair_value"
    OVERPRICED = "overpriced"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class DealWarningCode(StrEnum):
    HISTORICAL_UNAVAILABLE = "historical_unavailable"
    MARKET_UNAVAILABLE = "market_unavailable"
    HISTORICAL_STALE = "historical_stale"
    BENCHMARKS_DISAGREE = "benchmarks_disagree"


_VERDICT_RANK = {
    DealVerdict.OVERPRICED: 0,
    DealVerdict.FAIR_VALUE: 1,
    DealVerdict.GOOD_VALUE: 2,
    DealVerdict.EXCELLENT_VALUE: 3,
}


def _aware(value: object, name: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value


@dataclass(frozen=True, slots=True)
class DealEvaluationPolicy:
    """Explicit thresholds and evidence requirements.

    Discounts are fractions of the benchmark: ``0.10`` means the target is 10%
    below it. Higher is better.
    """

    as_of: datetime
    excellent_threshold: Decimal = Decimal("0.20")
    good_threshold: Decimal = Decimal("0.10")
    fair_threshold: Decimal = Decimal("-0.05")
    minimum_history_confidence: Confidence = Confidence.LIMITED_DATA
    min_market_offers: int = 1
    allow_stale_history: bool = False
    percentage_scale: int = 6

    def __post_init__(self) -> None:
        _aware(self.as_of, "as_of")
        for name in ("excellent_threshold", "good_threshold", "fair_threshold"):
            value = getattr(self, name)
            if not isinstance(value, Decimal):
                raise TypeError(f"{name} must be a Decimal")
            if not value.is_finite():
                raise ValueError(f"{name} must be finite")
        if not (
            self.excellent_threshold
            > self.good_threshold
            > self.fair_threshold
        ):
            raise ValueError(
                "thresholds must satisfy excellent > good > fair"
            )
        if not isinstance(self.minimum_history_confidence, Confidence):
            raise TypeError("minimum_history_confidence must be a Confidence")
        if (
            isinstance(self.min_market_offers, bool)
            or not isinstance(self.min_market_offers, int)
            or self.min_market_offers < 1
        ):
            raise ValueError("min_market_offers must be a positive integer")
        if not isinstance(self.allow_stale_history, bool):
            raise TypeError("allow_stale_history must be a bool")
        if (
            isinstance(self.percentage_scale, bool)
            or not isinstance(self.percentage_scale, int)
            or self.percentage_scale < 0
        ):
            raise ValueError("percentage_scale must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class DealWarning:
    code: DealWarningCode
    detail: str

    def __post_init__(self) -> None:
        if not isinstance(self.code, DealWarningCode):
            raise TypeError("code must be a DealWarningCode")
        if not isinstance(self.detail, str) or not self.detail.strip():
            raise ValueError("detail must be a non-empty string")


@dataclass(frozen=True, slots=True)
class HistoricalEvidence:
    available: bool
    reason: str | None
    benchmark: Money | None
    mean: Money | None
    median: Money | None
    discount_vs_median: Decimal | None
    discount_vs_mean: Decimal | None
    observation_count: int
    confidence: Confidence | None
    is_stale: bool | None
    verdict: DealVerdict | None


@dataclass(frozen=True, slots=True)
class MarketEvidence:
    available: bool
    reason: str | None
    target_price: Money | None
    cheapest: Money | None
    median: Money | None
    discount_vs_cheapest: Decimal | None
    offer_count: int
    fx_snapshots: tuple[ExchangeRateSnapshot, ...]
    verdict: DealVerdict | None


@dataclass(frozen=True, slots=True)
class DealEvidence:
    historical: HistoricalEvidence
    market: MarketEvidence
    warnings: tuple[DealWarning, ...]


@dataclass(frozen=True, slots=True)
class DealEvaluation:
    verdict: DealVerdict
    evidence: DealEvidence
    as_of: datetime
    policy: DealEvaluationPolicy

    def __post_init__(self) -> None:
        if not isinstance(self.verdict, DealVerdict):
            raise TypeError("verdict must be a DealVerdict")
        if not isinstance(self.evidence, DealEvidence):
            raise TypeError("evidence must be DealEvidence")
        _aware(self.as_of, "as_of")
        if not isinstance(self.policy, DealEvaluationPolicy):
            raise TypeError("policy must be a DealEvaluationPolicy")


def _confidence_rank(confidence: Confidence) -> int:
    return {
        Confidence.INSUFFICIENT_DATA: 0,
        Confidence.LIMITED_DATA: 1,
        Confidence.SUFFICIENT_DATA: 2,
    }[confidence]


def _discount(
    target: Decimal,
    benchmark: Decimal,
    scale: int,
) -> Decimal | None:
    if benchmark == 0:
        return None
    digits = len(str(abs(target))) + len(str(abs(benchmark))) + scale + 10
    with localcontext() as context:
        context.prec = max(digits, 28)
        context.rounding = ROUND_HALF_UP
        value = ((benchmark - target) / benchmark).quantize(
            Decimal(1).scaleb(-scale),
            rounding=ROUND_HALF_UP,
        )
    return value


def _verdict(
    discount: Decimal | None,
    policy: DealEvaluationPolicy,
) -> DealVerdict | None:
    if discount is None:
        return None
    if discount >= policy.excellent_threshold:
        return DealVerdict.EXCELLENT_VALUE
    if discount >= policy.good_threshold:
        return DealVerdict.GOOD_VALUE
    if discount >= policy.fair_threshold:
        return DealVerdict.FAIR_VALUE
    return DealVerdict.OVERPRICED


def _median_money(values: list[Money]) -> Money | None:
    if not values:
        return None
    ordered = sorted(values, key=lambda item: item.amount)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    left = ordered[middle - 1].amount
    right = ordered[middle].amount
    with localcontext() as context:
        context.prec = max(
            len(left.as_tuple().digits) + len(right.as_tuple().digits) + 5,
            28,
        )
        context.rounding = ROUND_HALF_UP
        return Money((left + right) / Decimal(2), ordered[0].currency)


def _historical(
    target: Offer,
    statistics: PriceStatistics | None,
    policy: DealEvaluationPolicy,
) -> HistoricalEvidence:
    unavailable = HistoricalEvidence(
        available=False,
        reason=None,
        benchmark=None,
        mean=None,
        median=None,
        discount_vs_median=None,
        discount_vs_mean=None,
        observation_count=0,
        confidence=None,
        is_stale=None,
        verdict=None,
    )
    if statistics is None:
        return replace(unavailable, reason="no statistics")
    if statistics.currency != target.price.currency:
        return replace(
            unavailable,
            reason=(
                f"statistics currency {statistics.currency} does not match "
                f"offer currency {target.price.currency}"
            ),
            observation_count=statistics.eligible_observation_count,
            confidence=statistics.confidence,
            is_stale=statistics.is_stale,
        )
    if (
        _confidence_rank(statistics.confidence)
        < _confidence_rank(policy.minimum_history_confidence)
    ):
        return replace(
            unavailable,
            reason=f"confidence {statistics.confidence.value} is below policy",
            observation_count=statistics.eligible_observation_count,
            confidence=statistics.confidence,
            is_stale=statistics.is_stale,
        )
    if statistics.is_stale and not policy.allow_stale_history:
        return replace(
            unavailable,
            reason="historical benchmark is stale",
            observation_count=statistics.eligible_observation_count,
            confidence=statistics.confidence,
            is_stale=True,
        )
    if statistics.median is None or statistics.median.amount == 0:
        return replace(
            unavailable,
            reason="historical median is missing or zero",
            observation_count=statistics.eligible_observation_count,
            confidence=statistics.confidence,
            is_stale=statistics.is_stale,
        )

    discount_median = _discount(
        target.price.amount,
        statistics.median.amount,
        policy.percentage_scale,
    )
    discount_mean = (
        _discount(
            target.price.amount,
            statistics.mean.amount,
            policy.percentage_scale,
        )
        if statistics.mean is not None
        else None
    )
    return HistoricalEvidence(
        available=True,
        reason=None,
        benchmark=statistics.median,
        mean=statistics.mean,
        median=statistics.median,
        discount_vs_median=discount_median,
        discount_vs_mean=discount_mean,
        observation_count=statistics.eligible_observation_count,
        confidence=statistics.confidence,
        is_stale=statistics.is_stale,
        verdict=_verdict(discount_median, policy),
    )


def _market(
    target: Offer,
    comparison: OfferComparison | None,
    policy: DealEvaluationPolicy,
) -> MarketEvidence:
    unavailable = MarketEvidence(
        available=False,
        reason=None,
        target_price=None,
        cheapest=None,
        median=None,
        discount_vs_cheapest=None,
        offer_count=0,
        fx_snapshots=(),
        verdict=None,
    )
    if comparison is None:
        return replace(unavailable, reason="no comparison")

    target_ranked = next(
        (
            item
            for item in comparison.comparable
            if item.offer.offer_key == target.offer_key
        ),
        None,
    )
    if target_ranked is None:
        return replace(
            unavailable,
            reason="target offer is not in the comparable set",
        )

    competitors = [
        item
        for item in comparison.comparable
        if item.offer.offer_key != target.offer_key
    ]
    if len(competitors) < policy.min_market_offers:
        return replace(
            unavailable,
            reason=(
                f"{len(competitors)} comparable competitors is below "
                f"policy minimum {policy.min_market_offers}"
            ),
            target_price=target_ranked.exact_comparison_price,
            offer_count=len(competitors),
        )

    cheapest = min(
        (item.exact_comparison_price for item in competitors),
        key=lambda money: money.amount,
    )
    median = _median_money(
        [item.exact_comparison_price for item in competitors]
    )
    discount = _discount(
        target_ranked.exact_comparison_price.amount,
        cheapest.amount,
        policy.percentage_scale,
    )

    unique_fx: dict[str, ExchangeRateSnapshot] = {}
    for item in (target_ranked, *competitors):
        snapshot = item.fx_snapshot
        if snapshot is not None:
            unique_fx[snapshot.to_json()] = snapshot

    return MarketEvidence(
        available=True,
        reason=None,
        target_price=target_ranked.exact_comparison_price,
        cheapest=cheapest,
        median=median,
        discount_vs_cheapest=discount,
        offer_count=len(competitors),
        fx_snapshots=tuple(unique_fx[key] for key in sorted(unique_fx)),
        verdict=_verdict(discount, policy),
    )


def evaluate_deal(
    target: Offer,
    *,
    statistics: PriceStatistics | None = None,
    comparison: OfferComparison | None = None,
    policy: DealEvaluationPolicy,
) -> DealEvaluation:
    """Evaluate one offer against historical and market benchmarks."""

    if not isinstance(target, Offer):
        raise TypeError("target must be an Offer")
    if not isinstance(policy, DealEvaluationPolicy):
        raise TypeError("policy must be a DealEvaluationPolicy")

    historical = _historical(target, statistics, policy)
    market = _market(target, comparison, policy)

    warnings: list[DealWarning] = []
    if not historical.available:
        warnings.append(
            DealWarning(
                DealWarningCode.HISTORICAL_UNAVAILABLE,
                historical.reason or "historical benchmark unavailable",
            )
        )
    elif historical.is_stale:
        warnings.append(
            DealWarning(
                DealWarningCode.HISTORICAL_STALE,
                "historical benchmark is stale but was allowed by policy",
            )
        )
    if not market.available:
        warnings.append(
            DealWarning(
                DealWarningCode.MARKET_UNAVAILABLE,
                market.reason or "market benchmark unavailable",
            )
        )

    verdicts = [
        verdict for verdict in (historical.verdict, market.verdict) if verdict
    ]
    if not verdicts:
        overall = DealVerdict.INSUFFICIENT_EVIDENCE
    elif len(verdicts) == 1:
        overall = verdicts[0]
    else:
        overall = min(verdicts, key=lambda verdict: _VERDICT_RANK[verdict])
        if verdicts[0] != verdicts[1]:
            warnings.append(
                DealWarning(
                    DealWarningCode.BENCHMARKS_DISAGREE,
                    (
                        f"historical verdict {verdicts[0].value} differs from "
                        f"market verdict {verdicts[1].value}; the more "
                        "conservative verdict is reported"
                    ),
                )
            )

    return DealEvaluation(
        verdict=overall,
        evidence=DealEvidence(
            historical=historical,
            market=market,
            warnings=tuple(warnings),
        ),
        as_of=policy.as_of,
        policy=policy,
    )
