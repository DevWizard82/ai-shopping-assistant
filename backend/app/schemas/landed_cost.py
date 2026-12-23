"""Request/response schemas for landed-cost estimates."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

LogisticsStatus = Literal[
    "known", "estimated", "unknown", "exempt", "not_applicable"
]


class ShipmentContextCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    origin_country: str = Field(min_length=2, max_length=2)
    destination_country: str = Field(min_length=2, max_length=2)
    origin_postal_code: str | None = Field(default=None, max_length=20)
    destination_postal_code: str | None = Field(default=None, max_length=20)
    shipment_date: date | None = None

    @field_validator("origin_country", "destination_country")
    @classmethod
    def _country(cls, value: str) -> str:
        text = value.strip().upper()
        if len(text) != 2 or not text.isalpha():
            raise ValueError("must be a two-letter country code")
        return text


class LogisticsCostInputCreate(BaseModel):
    """One factual shipping/insurance/delivery input.

    Component is implied by the request field. Rates, rule outcomes and totals
    are deliberately not accepted here.
    """

    model_config = ConfigDict(extra="forbid")

    status: LogisticsStatus = "known"
    amount: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=38,
        decimal_places=18,
    )
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    source: str | None = Field(default=None, max_length=200)
    quote_reference: str | None = Field(default=None, max_length=200)
    observed_at: datetime | None = None
    shipment: ShipmentContextCreate | None = None
    explanation: str = Field(default="", max_length=2000)

    @field_validator("currency")
    @classmethod
    def _currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip().upper()
        if len(text) != 3 or not text.isalpha():
            raise ValueError("currency must be three letters")
        return text

    @field_validator("observed_at")
    @classmethod
    def _observed_at(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("observed_at must be timezone-aware")
        return value

    @model_validator(mode="after")
    def _amount_matches_status(self) -> "LogisticsCostInputCreate":
        if self.status in ("known", "estimated"):
            if self.amount is None or self.currency is None:
                raise ValueError(
                    "known/estimated inputs require amount and currency"
                )
        else:
            if self.amount is not None or self.currency is not None:
                raise ValueError(
                    f"{self.status} inputs must not carry amount or currency"
                )
            if not self.explanation.strip():
                raise ValueError(f"{self.status} inputs require an explanation")
        return self


class LandedCostEstimateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    listing_id: UUID
    import_regime: Literal["personal", "commercial"]
    hs_code: str | None = Field(default=None, max_length=50)
    country_of_origin: str | None = Field(default=None, min_length=2, max_length=2)
    as_of: date | None = None
    shipping: LogisticsCostInputCreate | None = None
    insurance: LogisticsCostInputCreate | None = None
    domestic_delivery: LogisticsCostInputCreate | None = None

    @field_validator("hs_code")
    @classmethod
    def _hs_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip()
        if not text:
            raise ValueError("hs_code must not be blank")
        return text

    @field_validator("country_of_origin")
    @classmethod
    def _origin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip().upper()
        if len(text) != 2 or not text.isalpha():
            raise ValueError("country_of_origin must be a two-letter country code")
        return text


class MoneyRead(BaseModel):
    amount: str
    currency: str


class ExchangeRateRead(BaseModel):
    base: str
    quote: str
    rate: str
    as_of: datetime | None = None
    source: str | None = None


class RuleReferenceRead(BaseModel):
    rule_id: str
    version: str
    source: str | None = None


class CostLineRead(BaseModel):
    component: str
    status: str
    amount: MoneyRead | None = None
    source_amount: MoneyRead | None = None
    exchange_rate: ExchangeRateRead | None = None
    basis: MoneyRead | None = None
    rate: str | None = None
    rule: RuleReferenceRead | None = None
    explanation: str = ""
    provenance: str | None = None


class MissingRequirementRead(BaseModel):
    component: str
    reason: str


class FxSnapshotRead(BaseModel):
    base: str
    quote: str
    rate: str
    source: str | None = None
    observed_at: datetime | None = None
    captured_at: datetime
    provider_id: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class CustomsResolutionRead(BaseModel):
    status: str
    reasons: list[str] = Field(default_factory=list)


class FxErrorRead(BaseModel):
    base: str
    quote: str
    reason: str


class LandedCostEstimateRead(BaseModel):
    id: UUID
    listing_id: UUID | None
    listing_title: str | None = None
    product_id: UUID | None = None
    status: str
    display_currency: str
    as_of: date
    item_price: MoneyRead
    known_subtotal: MoneyRead | None
    estimated_subtotal: MoneyRead | None
    exact_total: MoneyRead | None
    total: MoneyRead | None
    calculator_version: str
    rounding_scale: int
    rounding_mode: str
    lines: list[CostLineRead]
    missing: list[MissingRequirementRead]
    fx_snapshots: list[FxSnapshotRead]
    fx_errors: list[FxErrorRead] = Field(default_factory=list)
    rule_references: list[RuleReferenceRead]
    customs_resolution: CustomsResolutionRead
    created_at: datetime


class LandedCostEstimateSummaryRead(BaseModel):
    id: UUID
    listing_id: UUID | None
    listing_title: str | None = None
    product_id: UUID | None = None
    status: str
    total: MoneyRead | None
    created_at: datetime


class LandedCostInsightCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimate_id: UUID
    target_listing_id: UUID


class ComparabilityRead(BaseModel):
    status: str
    reasons: list[str]
    estimate_id: UUID
    target_offer_key: str
    owner_matches: bool
    listing_matches: bool | None
    product_matches: bool | None
    quantity_comparable: bool | None
    destination_comparable: bool | None
    import_regime_comparable: bool | None
    hs_code_comparable: bool | None
    origin_comparable: bool | None
    currency_supported: bool
    estimate_complete: bool
    estimate_fresh: bool
    fx_fresh: bool
    estimate_age: str | None
    evaluated_at: datetime


class InsightWarningRead(BaseModel):
    code: str
    detail: str


class LandedCostInsightRead(BaseModel):
    status: str
    absence_reason: str | None
    target_offer_key: str
    listing_id: UUID
    product_id: UUID
    estimate_id: UUID | None
    estimate_listing_id: UUID | None
    estimate_product_id: UUID | None
    comparability: ComparabilityRead | None
    listing_price: MoneyRead
    exact_total: MoneyRead | None
    display_total: MoneyRead | None
    display_currency: str
    estimate_created_at: datetime | None
    estimate_as_of: date | None
    fx_snapshots: list[FxSnapshotRead]
    rule_references: list[RuleReferenceRead]
    difference_from_listing_price: MoneyRead | None
    warnings: list[InsightWarningRead]


class LandedCostEstimateListRead(BaseModel):
    items: list[LandedCostEstimateSummaryRead]
    total_returned: int
    skip: int
    limit: int


__all__: list[str] = [
    "ComparabilityRead",
    "CostLineRead",
    "CustomsResolutionRead",
    "ExchangeRateRead",
    "FxErrorRead",
    "FxSnapshotRead",
    "InsightWarningRead",
    "LandedCostEstimateCreate",
    "LandedCostEstimateListRead",
    "LandedCostEstimateRead",
    "LandedCostEstimateSummaryRead",
    "LandedCostInsightCreate",
    "LandedCostInsightRead",
    "LogisticsCostInputCreate",
    "MissingRequirementRead",
    "MoneyRead",
    "RuleReferenceRead",
    "ShipmentContextCreate",
]
