"""Landed-cost application orchestration.

Resolves explicit FX snapshots and verified customs rules, maps factual
logistics inputs to A3.2 directives, calculates, and persists one immutable
estimate with everything needed to explain it.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.customs import (
    AmbiguousRuleError,
    CustomsRuleRegistry,
    ImportRegime,
    MissingClassificationError,
    RuleDependencyError,
    RuleQuery,
    RuleResolution,
)
from app.domain.landed_cost import (
    CostComponent,
    CostDirective,
    CostLine,
    CostStatus,
    ExchangeRate,
    ExchangeRates,
    LandedCostCalculator,
    LandedCostEstimate,
)
from app.domain.money import Money
from app.fx import (
    ExchangeRateFreshnessError,
    ExchangeRateProvider,
    ExchangeRateSnapshot,
    ExchangeRateUnavailableError,
    FreshnessPolicy,
    FxRateResolver,
)
from app.models import LandedCostEstimate as LandedCostEstimateModel
from app.repositories import (
    LandedCostEstimateRepository,
    ListingRepository,
)
from app.schemas.landed_cost import (
    LandedCostEstimateCreate,
    LogisticsCostInputCreate,
)
from app.shipping import CostInput, ShipmentContext, to_cost_directives

REQUIRED_TAX_COMPONENTS = (
    CostComponent.CUSTOMS_DUTY,
    CostComponent.IMPORT_VAT,
)


def _money(value: Money | None) -> dict | None:
    if value is None:
        return None
    return {"amount": str(value.amount), "currency": value.currency}


def _rate(value: ExchangeRate | None) -> dict | None:
    if value is None:
        return None
    return {
        "base": value.base,
        "quote": value.quote,
        "rate": str(value.rate),
        "as_of": value.as_of.isoformat() if value.as_of else None,
        "source": value.source,
    }


def _shipment(value: ShipmentContext) -> dict:
    return {
        "origin_country": value.origin_country,
        "destination_country": value.destination_country,
        "origin_postal_code": value.origin_postal_code,
        "destination_postal_code": value.destination_postal_code,
        "shipment_date": (
            value.shipment_date.isoformat() if value.shipment_date else None
        ),
    }


def _cost_input(value: CostInput) -> dict:
    return {
        "component": value.component.value,
        "status": value.status.value,
        "amount": _money(value.amount),
        "source": value.source,
        "quote_reference": value.quote_reference,
        "observed_at": value.observed_at.isoformat() if value.observed_at else None,
        "shipment": _shipment(value.shipment) if value.shipment else None,
        "explanation": value.explanation,
    }


def _line(value: CostLine) -> dict:
    return {
        "component": value.component.value,
        "status": value.status.value,
        "amount": _money(value.amount),
        "source_amount": _money(value.source_amount),
        "exchange_rate": _rate(value.exchange_rate),
        "basis": _money(value.basis),
        "rate": str(value.rate) if value.rate is not None else None,
        "rule": (
            {
                "rule_id": value.rule.rule_id,
                "version": value.rule.version,
                "source": value.rule.source,
            }
            if value.rule
            else None
        ),
        "explanation": value.explanation,
        "provenance": value.provenance,
    }


def _build_cost_input(
    component: CostComponent,
    payload: LogisticsCostInputCreate | None,
) -> CostInput | None:
    if payload is None:
        return None
    amount = (
        Money(payload.amount, payload.currency)
        if payload.amount is not None
        else None
    )
    shipment = (
        ShipmentContext(
            origin_country=payload.shipment.origin_country,
            destination_country=payload.shipment.destination_country,
            origin_postal_code=payload.shipment.origin_postal_code,
            destination_postal_code=payload.shipment.destination_postal_code,
            shipment_date=payload.shipment.shipment_date,
        )
        if payload.shipment
        else None
    )
    return CostInput(
        component=component,
        status=CostStatus(payload.status),
        amount=amount,
        source=payload.source,
        quote_reference=payload.quote_reference,
        observed_at=payload.observed_at,
        shipment=shipment,
        explanation=payload.explanation,
    )


class LandedCostService:
    def __init__(
        self,
        session: AsyncSession,
        exchange_rate_provider: ExchangeRateProvider,
        rule_registry: CustomsRuleRegistry,
        *,
        fx_max_age: timedelta = timedelta(hours=24),
        clock: Callable[[], datetime] | None = None,
    ):
        if not isinstance(rule_registry, CustomsRuleRegistry):
            raise TypeError("rule_registry must be a CustomsRuleRegistry")
        self.session = session
        self.repository = LandedCostEstimateRepository(session)
        self.listings = ListingRepository(session)
        self.rule_registry = rule_registry
        self.clock = clock or (lambda: datetime.now(UTC))
        self.fx = FxRateResolver(
            exchange_rate_provider,
            FreshnessPolicy(max_age=fx_max_age),
            clock=self.clock,
        )

    async def create_estimate(
        self,
        user_id: UUID,
        data: LandedCostEstimateCreate,
    ) -> LandedCostEstimateModel:
        if not isinstance(data, LandedCostEstimateCreate):
            raise TypeError("data must be a LandedCostEstimateCreate")

        listing = await self.listings.get_by_id(data.listing_id)
        if listing is None:
            raise NotFoundError("Listing not found")

        # Capture every listing fact before ending the read transaction: live
        # FX/customs providers must not be called while a DB transaction is open.
        listing_id = listing.id
        listing_product_id = listing.product_id
        listing_retailer_id = listing.retailer_id
        listing_title = listing.title
        listing_url = listing.url
        item = Money(listing.price, listing.currency)
        as_of = data.as_of or self.clock().date()
        await self.session.rollback()

        logistics = tuple(
            value
            for value in (
                _build_cost_input(
                    CostComponent.INTERNATIONAL_SHIPPING, data.shipping
                ),
                _build_cost_input(CostComponent.INSURANCE, data.insurance),
                _build_cost_input(
                    CostComponent.DOMESTIC_DELIVERY, data.domestic_delivery
                ),
            )
            if value is not None
        )
        directives = list(to_cost_directives(logistics))

        customs_directives, rule_references, customs_reasons, customs_status = (
            self._resolve_customs(data, as_of)
        )
        directives.extend(customs_directives)

        rates, fx_snapshots, fx_errors = await self._resolve_fx(
            item, directives
        )
        result = LandedCostCalculator(rates).calculate(item, directives)

        input_snapshot = {
            "listing_id": str(listing_id),
            "product_id": str(listing_product_id),
            "retailer_id": str(listing_retailer_id),
            "listing_title": listing_title,
            "listing_url": listing_url,
            "item_price": _money(item),
            "import_regime": data.import_regime,
            "hs_code": data.hs_code,
            "country_of_origin": data.country_of_origin,
            "as_of": as_of.isoformat(),
            "logistics": [_cost_input(value) for value in logistics],
        }
        calculation_snapshot = self._calculation_snapshot(
            result,
            as_of=as_of,
            item=item,
            fx_snapshots=fx_snapshots,
            fx_errors=fx_errors,
            rule_references=rule_references,
            customs_status=customs_status,
            customs_reasons=customs_reasons,
        )

        estimate = LandedCostEstimateModel(
            user_id=user_id,
            listing_id=listing_id,
            status=result.status.value,
            display_currency=result.display_currency,
            item_price_amount=item.amount,
            item_price_currency=item.currency,
            known_subtotal_amount=(
                result.known_subtotal.amount if result.known_subtotal else None
            ),
            estimated_subtotal_amount=(
                result.estimated_subtotal.amount
                if result.estimated_subtotal
                else None
            ),
            exact_total_amount=(
                result.exact_total.amount if result.exact_total else None
            ),
            total_amount=result.total.amount if result.total else None,
            calculator_version=result.calculator_version,
            rounding_scale=result.rounding.scale,
            rounding_mode=result.rounding.rounding,
            input_snapshot=input_snapshot,
            calculation_snapshot=calculation_snapshot,
        )

        try:
            created = await self.repository.create(estimate)
            await self.session.commit()
            await self.session.refresh(created)
            return created
        except Exception:
            await self.session.rollback()
            raise

    def _resolve_customs(
        self,
        data: LandedCostEstimateCreate,
        as_of: date,
    ) -> tuple[list[CostDirective], list[dict], list[str], str]:
        query = RuleQuery(
            import_regime=ImportRegime(data.import_regime),
            as_of=as_of,
            hs_code=data.hs_code,
            country_of_origin=data.country_of_origin,
        )
        reasons: list[str] = []
        resolution: RuleResolution | None = None
        try:
            resolution = self.rule_registry.resolve(query)
        except MissingClassificationError as exc:
            reasons.append(str(exc))
        except (AmbiguousRuleError, RuleDependencyError) as exc:
            raise ConflictError("Applicable customs rules are ambiguous") from exc

        if resolution is not None:
            reasons.extend(resolution.reasons)

        directives = list(resolution.directives) if resolution else []
        covered = {directive.component for directive in directives}
        for component in REQUIRED_TAX_COMPONENTS:
            if component not in covered:
                directives.append(
                    CostDirective(
                        component,
                        status=CostStatus.UNKNOWN,
                        explanation=(
                            "no verified customs/tax rule resolved for "
                            f"{component.value}"
                            + (f": {'; '.join(reasons)}" if reasons else "")
                        ),
                    )
                )

        references = [
            {
                "rule_id": rule.rule_id,
                "version": rule.version,
                "component": rule.component.value,
                "source": rule.source.url,
            }
            for rule in (resolution.rules if resolution else ())
        ]
        status = (
            resolution.status.value
            if resolution is not None
            else "unresolved"
        )
        return directives, references, reasons, status

    async def _resolve_fx(
        self,
        item: Money,
        directives: list[CostDirective],
    ) -> tuple[ExchangeRates, list[dict], list[dict]]:
        currencies = {item.currency}
        for directive in directives:
            if directive.amount is not None:
                currencies.add(directive.amount.currency)

        pairs = sorted(
            (currency, "MAD")
            for currency in currencies
            if currency != "MAD"
        )
        snapshots: list[ExchangeRateSnapshot] = []
        errors: list[dict] = []
        for base, quote in pairs:
            try:
                snapshots.append(await self.fx.resolve(base, quote))
            except (ExchangeRateUnavailableError, ExchangeRateFreshnessError) as exc:
                errors.append(
                    {
                        "base": base,
                        "quote": quote,
                        "reason": str(exc),
                    }
                )

        rates = ExchangeRates(
            tuple(snapshot.to_exchange_rate() for snapshot in snapshots)
        )
        return (
            rates,
            [snapshot.to_dict() for snapshot in snapshots],
            errors,
        )

    def _calculation_snapshot(
        self,
        result: LandedCostEstimate,
        *,
        as_of: date,
        item: Money,
        fx_snapshots: list[dict],
        fx_errors: list[dict],
        rule_references: list[dict],
        customs_status: str,
        customs_reasons: list[str],
    ) -> dict:
        return {
            "status": result.status.value,
            "is_complete": result.is_complete,
            "display_currency": result.display_currency,
            "as_of": as_of.isoformat(),
            "item_price": _money(item),
            "known_subtotal": _money(result.known_subtotal),
            "estimated_subtotal": _money(result.estimated_subtotal),
            "exact_total": _money(result.exact_total),
            "total": _money(result.total),
            "calculator_version": result.calculator_version,
            "rounding_scale": result.rounding.scale,
            "rounding_mode": result.rounding.rounding,
            "lines": [_line(line) for line in result.lines],
            "missing": [
                {"component": item.component.value, "reason": item.reason}
                for item in result.missing
            ],
            "fx_snapshots": fx_snapshots,
            "fx_errors": fx_errors,
            "rule_references": rule_references,
            "customs_resolution": {
                "status": customs_status,
                "reasons": customs_reasons,
            },
        }

    async def get_estimate(
        self,
        user_id: UUID,
        estimate_id: UUID,
    ) -> LandedCostEstimateModel:
        estimate = await self.repository.get_by_id(estimate_id)
        if estimate is None or estimate.user_id != user_id:
            raise NotFoundError("Landed-cost estimate not found")
        return estimate

    async def list_estimates(
        self,
        user_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> list[LandedCostEstimateModel]:
        return await self.repository.get_by_user(user_id, skip=skip, limit=limit)
