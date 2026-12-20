"""Public read schemas for normalized catalogue data."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.normalization.values import ValueState


class TextScalarRead(BaseModel):
    kind: Literal["text"] = "text"
    original: str
    display: str
    match_key: str


class QuantityScalarRead(BaseModel):
    kind: Literal["quantity"] = "quantity"
    unit: str
    amount: str
    original_unit: str | None = None


class MeasureScalarRead(BaseModel):
    kind: Literal["attribute_measure"] = "attribute_measure"
    unit: str
    amount: str
    original_unit: str | None = None


class BooleanScalarRead(BaseModel):
    kind: Literal["boolean"] = "boolean"
    value: bool


class CategoricalScalarRead(BaseModel):
    kind: Literal["categorical"] = "categorical"
    vocabulary: str
    canonical: str
    original: str


class ResolutionScalarRead(BaseModel):
    kind: Literal["display_resolution"] = "display_resolution"
    short_side_px: int
    long_side_px: int
    original: str


class GtinScalarRead(BaseModel):
    kind: Literal["gtin"] = "gtin"
    value: str
    original: str


class MpnScalarRead(BaseModel):
    kind: Literal["mpn"] = "mpn"
    value: str
    manufacturer_scope: str | None
    original: str


class VersionScalarRead(BaseModel):
    kind: Literal["version"] = "version"
    major: int
    minor: int | None
    patch: int | None


class OperatingSystemScalarRead(BaseModel):
    kind: Literal["operating_system"] = "operating_system"
    family: str
    version: VersionScalarRead | None
    original: str


AttributeScalarRead = Annotated[
    TextScalarRead
    | QuantityScalarRead
    | MeasureScalarRead
    | BooleanScalarRead
    | CategoricalScalarRead
    | ResolutionScalarRead
    | GtinScalarRead
    | MpnScalarRead
    | VersionScalarRead
    | OperatingSystemScalarRead,
    Field(discriminator="kind"),
]


class NormalizedAttributeRead(BaseModel):
    key: str
    state: ValueState
    is_complete: bool | None
    values: list[AttributeScalarRead]
    candidates: list[AttributeScalarRead]
    candidates_truncated: bool = False


class ProductIdentifierRead(BaseModel):
    scheme: Literal["gtin", "mpn"]
    value: str
    role: str | None
    manufacturer_scope: str | None


class NormalizationMetadataRead(BaseModel):
    version: str | None
    generation: int
    normalized_at: datetime | None


class NormalizedProductRead(BaseModel):
    id: UUID
    name: str
    brand: str | None
    category: str | None
    status: str
    model_number: str | None
    description: str | None
    normalization: NormalizationMetadataRead
    attributes: list[NormalizedAttributeRead]
    identifiers: list[ProductIdentifierRead]


class OfferRetailerRead(BaseModel):
    id: UUID
    name: str
    country_code: str | None


class ProductOfferRead(BaseModel):
    id: UUID
    retailer: OfferRetailerRead
    title: str
    url: str
    price: str
    currency: str
    availability: str
    condition: str
    last_checked_at: datetime | None


class ProductOffersRead(BaseModel):
    items: list[ProductOfferRead]
    total: int
    skip: int
    limit: int
