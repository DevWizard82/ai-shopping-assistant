from datetime import UTC, datetime
from decimal import Decimal

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.money import Money
from app.domain.normalization.attribute_values import (
    AttributeKey,
    CategoricalValue,
)
from app.domain.normalization.attributes import AttributeRegistry
from app.domain.normalization.smartphone import SMARTPHONE_REGISTRY
from app.domain.normalization.units import Quantity, Unit
from app.services.extraction_candidate import build_extraction_candidate

OBSERVED_AT = datetime(2026, 1, 1, tzinfo=UTC)
GTIN = "4006381333931"


def extraction(**overrides) -> RetailerExtraction:
    data = {
        "source_url": "https://example.com/p",
        "retailer_sku": "SKU-1",
        "title": FieldExtraction.present("Samsung Galaxy S25"),
        "description": FieldExtraction.missing(),
        "brand": FieldExtraction.present("Samsung"),
        "gtin": FieldExtraction.missing(),
        "mpn": FieldExtraction.missing(),
        "model_attributes": {},
        "price": FieldExtraction.present(Money(Decimal("100.00"), "MAD")),
        "currency": FieldExtraction.present("MAD"),
        "availability": FieldExtraction.present("in_stock"),
        "images": FieldExtraction.missing(),
        "observed_at": OBSERVED_AT,
        "raw_payload": {"title": "Samsung Galaxy S25"},
    }
    data.update(overrides)
    return RetailerExtraction(**data)


def test_complete_extraction():
    candidate = build_extraction_candidate(
        extraction(
            gtin=FieldExtraction.present(GTIN),
            mpn=FieldExtraction.present("SM-S938B"),
            model_attributes={
                "storage": FieldExtraction.present("256 GB"),
                "ram": FieldExtraction.present("8 GB"),
                "color": FieldExtraction.present("black"),
                "sim_configuration": FieldExtraction.present("nano_sim"),
            },
        ),
        SMARTPHONE_REGISTRY,
    )

    assert candidate.attributes.get(AttributeKey("brand")) is not None
    assert candidate.attributes.get(AttributeKey("storage")) is not None
    assert candidate.attributes.get(AttributeKey("ram")) is not None
    assert candidate.attributes.get(AttributeKey("color")) is not None
    assert candidate.attributes.get(AttributeKey("sim_configuration")) is not None

    assert len(candidate.identifiers.gtin_claims) == 1
    assert len(candidate.identifiers.mpn_claims) == 1
    assert candidate.identifiers.mpn_claims[0].mpn.manufacturer_key == "samsung"
    assert candidate.identifiers.rejected == ()


def test_missing_optional_fields_yield_empty_candidate():
    candidate = build_extraction_candidate(
        extraction(
            title=FieldExtraction.missing(),
            description=FieldExtraction.missing(),
            brand=FieldExtraction.missing(),
            gtin=FieldExtraction.missing(),
            mpn=FieldExtraction.missing(),
            model_attributes={},
            price=FieldExtraction.missing(),
            currency=FieldExtraction.missing(),
            availability=FieldExtraction.missing(),
        ),
        SMARTPHONE_REGISTRY,
    )

    assert candidate.attributes.entries == ()
    assert candidate.identifiers.gtin_claims == ()
    assert candidate.identifiers.mpn_claims == ()
    assert candidate.identifiers.rejected == ()


def test_missing_identifiers():
    candidate = build_extraction_candidate(extraction(), SMARTPHONE_REGISTRY)

    assert candidate.identifiers.gtin_claims == ()
    assert candidate.identifiers.mpn_claims == ()


def test_gtin_extraction_canonicalizes_notation():
    candidate = build_extraction_candidate(
        extraction(gtin=FieldExtraction.present("4 006381 333931")),
        SMARTPHONE_REGISTRY,
    )

    claim = candidate.identifiers.gtin_claims[0]
    assert claim.gtin.canonical == "04006381333931"
    assert claim.role.value == "unit"


def test_mpn_scope_uses_brand_when_available():
    scoped = build_extraction_candidate(
        extraction(mpn=FieldExtraction.present("SM-S938B")),
        SMARTPHONE_REGISTRY,
    )
    unscoped = build_extraction_candidate(
        extraction(
            brand=FieldExtraction.missing(),
            mpn=FieldExtraction.present("SM-S938B"),
        ),
        SMARTPHONE_REGISTRY,
    )

    assert scoped.identifiers.mpn_claims[0].mpn.manufacturer_key == "samsung"
    assert unscoped.identifiers.mpn_claims[0].mpn.manufacturer_key is None


def test_multiple_identifier_claims():
    candidate = build_extraction_candidate(
        extraction(
            gtin=FieldExtraction.present(GTIN),
            mpn=FieldExtraction.present("SM-S938B"),
        ),
        SMARTPHONE_REGISTRY,
    )

    assert len(candidate.identifiers.gtin_claims) == 1
    assert len(candidate.identifiers.mpn_claims) == 1


def test_invalid_gtin_is_rejected_but_valid_mpn_is_kept():
    candidate = build_extraction_candidate(
        extraction(
            gtin=FieldExtraction.present("not-a-gtin"),
            mpn=FieldExtraction.present("SM-S938B"),
        ),
        SMARTPHONE_REGISTRY,
    )

    assert candidate.identifiers.gtin_claims == ()
    assert len(candidate.identifiers.mpn_claims) == 1
    assert len(candidate.identifiers.rejected) == 1
    assert candidate.identifiers.rejected[0].value.original == "not-a-gtin"


def test_unusable_attribute_value_is_omitted():
    candidate = build_extraction_candidate(
        extraction(
            model_attributes={"storage": FieldExtraction.present("256 XB")},
        ),
        SMARTPHONE_REGISTRY,
    )

    assert candidate.attributes.get(AttributeKey("storage")) is None


def test_category_specific_registry_filters_attributes():
    brand_only = AttributeRegistry(
        "test.category",
        (SMARTPHONE_REGISTRY.require(AttributeKey("brand")),),
    )

    candidate = build_extraction_candidate(
        extraction(
            model_attributes={"storage": FieldExtraction.present("256 GB")},
        ),
        brand_only,
    )

    assert candidate.attributes.get(AttributeKey("brand")) is not None
    assert candidate.attributes.get(AttributeKey("storage")) is None


def test_attribute_values_and_units_are_preserved():
    candidate = build_extraction_candidate(
        extraction(
            model_attributes={
                "storage": FieldExtraction.present("256 GB"),
                "color": FieldExtraction.present("black"),
            },
        ),
        SMARTPHONE_REGISTRY,
    )

    storage = candidate.attributes.get(AttributeKey("storage")).value.values[0]
    color = candidate.attributes.get(AttributeKey("color")).value.values[0]

    assert storage == Quantity(Decimal(256), Unit.GB)
    assert color == CategoricalValue("color", "black", "black")


def test_construction_is_deterministic():
    source = extraction(
        gtin=FieldExtraction.present(GTIN),
        model_attributes={"storage": FieldExtraction.present("256 GB")},
    )

    first = build_extraction_candidate(source, SMARTPHONE_REGISTRY)
    second = build_extraction_candidate(source, SMARTPHONE_REGISTRY)

    assert first == second


def test_normalization_reuses_the_shared_interpreter():
    from app.services import normalization
    from app.services.extraction_candidate import interpret_attribute

    assert normalization.interpret_attribute is interpret_attribute
