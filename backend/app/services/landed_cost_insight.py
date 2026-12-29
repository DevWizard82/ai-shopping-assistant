"""Owner-scoped composition of persisted estimates into A4.8 insights."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.customs import ImportRegime
from app.domain.landed_cost import (
    CostStatus,
    EstimateStatus,
    RuleReference,
)
from app.domain.money import Money
from app.domain.pricing import (
    ComparabilityPolicy,
    LandedCostEstimateReference,
    LandedCostInsight,
    Offer,
    TargetOfferContext,
    build_landed_cost_insight,
)
from app.fx import ExchangeRateSnapshot, FreshnessPolicy
from app.models import LandedCostEstimate, ProductListing
from app.repositories import LandedCostEstimateRepository, ListingRepository


def _utc(value: datetime) -> datetime:
    """SQLite test databases return naive timestamps; stored values are UTC."""

    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _money(value: object) -> Money | None:
    if not isinstance(value, dict):
        return None
    amount = value.get("amount")
    currency = value.get("currency")
    if not isinstance(amount, str) or not isinstance(currency, str):
        return None
    try:
        return Money(Decimal(amount), currency)
    except (InvalidOperation, TypeError, ValueError):
        return None


def _uuid(value: object) -> UUID | None:
    if value is None:
        return None
    try:
        return UUID(str(value))
    except (TypeError, ValueError):
        return None


def _fx_snapshot(value: object) -> ExchangeRateSnapshot | None:
    if not isinstance(value, dict):
        return None
    try:
        captured = datetime.fromisoformat(str(value["captured_at"]))
        observed = value.get("observed_at")
        metadata = value.get("metadata") or {}
        return ExchangeRateSnapshot(
            base=str(value["base"]),
            quote=str(value["quote"]),
            rate=Decimal(str(value["rate"])),
            source=value.get("source"),
            observed_at=(
                datetime.fromisoformat(str(observed)) if observed else None
            ),
            captured_at=captured,
            provider_id=value.get("provider_id"),
            metadata=tuple(metadata.items()) if isinstance(metadata, dict) else (),
        )
    except (KeyError, TypeError, ValueError, InvalidOperation):
        return None


def _scenario(snapshot: dict) -> dict:
    raw_regime = snapshot.get("import_regime")
    try:
        regime = ImportRegime(raw_regime) if raw_regime else None
    except ValueError:
        regime = None

    destinations = {
        str(item["shipment"]["destination_country"]).upper()
        for item in snapshot.get("logistics", [])
        if isinstance(item, dict)
        and isinstance(item.get("shipment"), dict)
        and item["shipment"].get("destination_country")
    }
    return {
        "import_regime": regime,
        "hs_code": (
            str(snapshot["hs_code"]) if snapshot.get("hs_code") else None
        ),
        "country_of_origin": (
            str(snapshot["country_of_origin"]).upper()
            if snapshot.get("country_of_origin")
            else None
        ),
        "destination_country": (
            next(iter(destinations)) if len(destinations) == 1 else None
        ),
    }


def _estimate_reference(estimate: LandedCostEstimate) -> LandedCostEstimateReference:
    inputs = estimate.input_snapshot or {}
    calculation = estimate.calculation_snapshot or {}
    scenario = _scenario(inputs)

    line_statuses = []
    for line in calculation.get("lines", []):
        try:
            line_statuses.append(CostStatus(line["status"]))
        except (KeyError, TypeError, ValueError):
            continue

    rule_references = []
    for reference in calculation.get("rule_references", []):
        if not isinstance(reference, dict):
            continue
        rule_id = reference.get("rule_id")
        version = reference.get("version")
        if isinstance(rule_id, str) and isinstance(version, str):
            rule_references.append(
                RuleReference(rule_id, version, reference.get("source"))
            )

    fx_snapshots = tuple(
        snapshot
        for snapshot in (
            _fx_snapshot(value)
            for value in calculation.get("fx_snapshots", [])
        )
        if snapshot is not None
    )
    created_at = _utc(estimate.created_at)
    as_of_text = calculation.get("as_of")
    try:
        as_of = date.fromisoformat(as_of_text) if as_of_text else created_at.date()
    except ValueError:
        as_of = created_at.date()

    customs = calculation.get("customs_resolution")
    customs_status = (
        str(customs.get("status"))
        if isinstance(customs, dict) and customs.get("status")
        else "unresolved"
    )

    return LandedCostEstimateReference(
        estimate_id=estimate.id,
        owner_id=estimate.user_id,
        listing_id=estimate.listing_id,
        product_id=_uuid(inputs.get("product_id")),
        status=EstimateStatus(estimate.status),
        display_currency=estimate.display_currency,
        exact_total=_money(calculation.get("exact_total")),
        total=_money(calculation.get("total")),
        line_statuses=tuple(line_statuses),
        customs_status=customs_status,
        created_at=created_at,
        as_of=as_of,
        fx_snapshots=fx_snapshots,
        rule_references=tuple(rule_references),
        quantity=None,
        destination_country=scenario["destination_country"],
        import_regime=scenario["import_regime"],
        hs_code=scenario["hs_code"],
        country_of_origin=scenario["country_of_origin"],
    )


def _target(
    listing: ProductListing,
    requester_id: UUID,
    reference: LandedCostEstimateReference,
) -> TargetOfferContext:
    observed_at = _utc(listing.last_checked_at or listing.updated_at)
    return TargetOfferContext(
        offer=Offer(
            offer_key=str(listing.id),
            product_id=listing.product_id,
            listing_id=listing.id,
            retailer_id=listing.retailer_id,
            price=Money(listing.price, listing.currency),
            observed_at=observed_at,
            source="product_listing",
            availability=listing.availability,
            condition=listing.condition,
        ),
        requester_id=requester_id,
        quantity=None,
        destination_country=reference.destination_country,
        import_regime=reference.import_regime,
        hs_code=reference.hs_code,
        country_of_origin=reference.country_of_origin,
    )


class LandedCostInsightService:
    """Read-only, owner-scoped composition; it never recalculates an estimate."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        clock: Callable[[], datetime] | None = None,
    ):
        self.session = session
        self.estimates = LandedCostEstimateRepository(session)
        self.listings = ListingRepository(session)
        self.clock = clock or (lambda: datetime.now(UTC))

    def _policy(self, now: datetime) -> ComparabilityPolicy:
        window = timedelta(seconds=settings.fx_max_age_seconds)
        return ComparabilityPolicy(
            as_of=now,
            estimate_freshness=FreshnessPolicy(window),
            fx_freshness=FreshnessPolicy(window),
            # A3 does not model quantity; it stays unknown rather than inferred.
            require_quantity=False,
            require_destination=True,
            require_import_regime=True,
            require_hs_code=True,
            require_origin=True,
        )

    async def get_insight(
        self,
        user_id: UUID,
        estimate_id: UUID,
        target_listing_id: UUID,
    ) -> LandedCostInsight:
        estimate = await self.estimates.get_by_id(estimate_id)
        if estimate is None or estimate.user_id != user_id:
            raise NotFoundError("Landed-cost estimate not found")

        listing = await self.listings.get_by_id(target_listing_id)
        if listing is None:
            raise NotFoundError("Product listing not found")
        if listing.product_id is None:
            raise NotFoundError("Listing has no canonical product association")

        reference = _estimate_reference(estimate)
        target = _target(listing, user_id, reference)
        return build_landed_cost_insight(
            target,
            reference,
            self._policy(self.clock()),
        )
