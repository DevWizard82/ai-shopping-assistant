"""Explicit mappers for normalized catalogue read models."""

from __future__ import annotations

from app.domain.normalization.attribute_set import AttributeEntry, AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeMeasure,
    AttributeValue,
    CategoricalValue,
    DisplayResolution,
    OperatingSystem,
    Version,
)
from app.domain.normalization.identifiers import VariantIdentifiers as Claims
from app.domain.normalization.text import NormalizedText
from app.domain.normalization.units import Quantity
from app.domain.normalization.values import ValueState
from app.models import Product, ProductListing, Retailer
from app.schemas.normalized_product import (
    AttributeScalarRead,
    BooleanScalarRead,
    CategoricalScalarRead,
    GtinScalarRead,
    MeasureScalarRead,
    MpnScalarRead,
    NormalizationMetadataRead,
    NormalizedAttributeRead,
    NormalizedProductRead,
    OfferRetailerRead,
    OperatingSystemScalarRead,
    ProductIdentifierRead,
    ProductOfferRead,
    QuantityScalarRead,
    ResolutionScalarRead,
    TextScalarRead,
    VersionScalarRead,
)

__all__ = [
    "attribute_entry_to_read",
    "normalized_product_to_read",
    "offer_to_read",
]

MAX_CANDIDATES = 10


def _version_to_read(version: Version | None) -> VersionScalarRead | None:
    if version is None:
        return None
    return VersionScalarRead(
        major=version.major,
        minor=version.minor,
        patch=version.patch,
    )


def _scalar_to_read(scalar) -> AttributeScalarRead:
    if isinstance(scalar, NormalizedText):
        return TextScalarRead(
            original=scalar.original,
            display=scalar.display,
            match_key=scalar.match_key,
        )
    if isinstance(scalar, Quantity):
        return QuantityScalarRead(
            unit=scalar.unit.value,
            amount=str(scalar.amount),
            original_unit=scalar.original_unit,
        )
    if isinstance(scalar, AttributeMeasure):
        return MeasureScalarRead(
            unit=scalar.unit.value,
            amount=str(scalar.amount),
            original_unit=scalar.original_unit,
        )
    if isinstance(scalar, bool):
        return BooleanScalarRead(value=scalar)
    if isinstance(scalar, CategoricalValue):
        return CategoricalScalarRead(
            vocabulary=scalar.vocabulary,
            canonical=scalar.canonical,
            original=scalar.original,
        )
    if isinstance(scalar, DisplayResolution):
        return ResolutionScalarRead(
            short_side_px=scalar.short_side_px,
            long_side_px=scalar.long_side_px,
            original=scalar.original,
        )
    if isinstance(scalar, Version):
        return VersionScalarRead(
            major=scalar.major,
            minor=scalar.minor,
            patch=scalar.patch,
        )
    if isinstance(scalar, OperatingSystem):
        return OperatingSystemScalarRead(
            family=scalar.family.value,
            version=_version_to_read(scalar.version),
            original=scalar.original,
        )

    # Identifier scalars are surfaced through the identifiers section.
    from app.domain.normalization.identifiers import Gtin, Mpn

    if isinstance(scalar, Gtin):
        return GtinScalarRead(value=scalar.canonical, original=scalar.original)
    if isinstance(scalar, Mpn):
        return MpnScalarRead(
            value=scalar.normalized,
            manufacturer_scope=scalar.manufacturer_key,
            original=scalar.original,
        )

    raise TypeError(f"unsupported attribute scalar: {type(scalar).__name__}")


def attribute_entry_to_read(entry: AttributeEntry) -> NormalizedAttributeRead:
    resolution = entry.resolution
    selected = (
        resolution.value if isinstance(resolution.value, AttributeValue) else None
    )

    selected_values = list(selected.values) if selected is not None else []
    distinct: list = []
    for evidence in resolution.evidence:
        payload = evidence.value
        if not isinstance(payload, AttributeValue):
            continue
        for scalar in payload.values:
            if scalar not in distinct:
                distinct.append(scalar)

    candidates = [scalar for scalar in distinct if scalar not in selected_values]

    return NormalizedAttributeRead(
        key=entry.key.value,
        state=resolution.state,
        is_complete=selected.is_complete if selected is not None else None,
        values=[_scalar_to_read(scalar) for scalar in selected_values],
        candidates=[_scalar_to_read(scalar) for scalar in candidates[:MAX_CANDIDATES]],
        candidates_truncated=len(candidates) > MAX_CANDIDATES,
    )


def _identifier_reads(identifiers: Claims) -> list[ProductIdentifierRead]:
    reads = [
        ProductIdentifierRead(
            scheme="gtin",
            value=claim.gtin.canonical,
            role=claim.role.value,
            manufacturer_scope=None,
        )
        for claim in identifiers.gtin_claims
    ] + [
        ProductIdentifierRead(
            scheme="mpn",
            value=claim.mpn.normalized,
            role=None,
            manufacturer_scope=claim.mpn.manufacturer_key,
        )
        for claim in identifiers.mpn_claims
    ]
    return sorted(
        reads,
        key=lambda item: (
            item.scheme,
            item.value,
            item.role or "",
            item.manufacturer_scope or "",
        ),
    )


def _attribute_reads(attributes: AttributeSet) -> list[NormalizedAttributeRead]:
    """Map every registered key, marking absent evidence explicitly missing."""
    entries = {entry.key: entry for entry in attributes.entries}
    reads = []
    for definition in attributes.registry.definitions:
        entry = entries.get(definition.key)
        if entry is not None:
            reads.append(attribute_entry_to_read(entry))
        else:
            reads.append(
                NormalizedAttributeRead(
                    key=definition.key.value,
                    state=ValueState.MISSING,
                    is_complete=None,
                    values=[],
                    candidates=[],
                )
            )
    return sorted(reads, key=lambda item: item.key)


def normalized_product_to_read(
    product: Product,
    attributes: AttributeSet,
    identifiers: Claims,
) -> NormalizedProductRead:
    return NormalizedProductRead(
        id=product.id,
        name=product.name,
        brand=product.brand,
        category=product.category,
        status=product.status,
        model_number=product.model_number,
        description=product.description,
        normalization=NormalizationMetadataRead(
            version=product.normalization_version,
            generation=product.normalization_generation,
            normalized_at=product.normalized_at,
        ),
        attributes=_attribute_reads(attributes),
        identifiers=_identifier_reads(identifiers),
    )


def offer_to_read(
    listing: ProductListing,
    retailer: Retailer,
) -> ProductOfferRead:
    return ProductOfferRead(
        id=listing.id,
        retailer=OfferRetailerRead(
            id=retailer.id,
            name=retailer.name,
            country_code=retailer.country_code,
        ),
        title=listing.title,
        url=listing.url,
        price=str(listing.price),
        currency=listing.currency,
        availability=listing.availability,
        condition=listing.condition,
        last_checked_at=listing.last_checked_at,
    )
