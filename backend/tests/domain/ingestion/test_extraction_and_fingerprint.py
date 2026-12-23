from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from decimal import Decimal
from types import MappingProxyType

import pytest

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction
from app.domain.ingestion.fingerprint import (
    FINGERPRINT_FIELDS,
    _tagged,
    content_fingerprint,
    extraction_content_document,
)
from app.domain.money import Money
from app.integrations.retailer import RetailerAdapter


def extraction(**overrides) -> RetailerExtraction:
    data = {
        "source_url": "https://Example.com/product/1?utm_source=x",
        "retailer_sku": "SKU-1",
        "title": FieldExtraction.present("Samsung Galaxy S25"),
        "description": FieldExtraction.missing(),
        "brand": FieldExtraction.present("Samsung"),
        "gtin": FieldExtraction.present("4006381333931"),
        "mpn": FieldExtraction.unavailable(),
        "model_attributes": {"storage": FieldExtraction.present("256 GB")},
        "price": FieldExtraction.present(Money(Decimal("199.99"), "MAD")),
        "currency": FieldExtraction.present("MAD"),
        "availability": FieldExtraction.present("in_stock"),
        "images": FieldExtraction.present(("https://example.com/a.jpg",)),
        "observed_at": datetime(2026, 1, 1, tzinfo=UTC),
        "raw_payload": {"b": 2, "a": [1, {"c": 3}]},
    }
    data.update(overrides)
    return RetailerExtraction(**data)


# --- RetailerExtraction ---------------------------------------------------


def test_valid_extraction_freezes_payload_and_attributes():
    item = extraction()

    assert isinstance(item.raw_payload, MappingProxyType)
    assert item.raw_payload["a"] == (1, MappingProxyType({"c": 3}))

    with pytest.raises(TypeError):
        item.raw_payload["x"] = 1


def test_extraction_is_immutable():
    item = extraction()

    with pytest.raises(FrozenInstanceError):
        item.retailer_sku = "other"


def test_naive_timestamp_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        extraction(observed_at=datetime(2026, 1, 1))


def test_invalid_source_url_is_rejected():
    with pytest.raises(ValueError):
        extraction(source_url="ftp://example.com/product")


def test_price_requires_matching_present_currency():
    with pytest.raises(ValueError, match="requires a present currency"):
        extraction(currency=FieldExtraction.missing())

    with pytest.raises(ValueError, match="match the price"):
        extraction(currency=FieldExtraction.present("EUR"))

    with pytest.raises(ValueError, match="requires a present currency"):
        extraction(currency=FieldExtraction.failed("currency parser"))


def test_price_present_must_be_money():
    with pytest.raises(TypeError, match="Money"):
        extraction(price=FieldExtraction.present(Decimal(10)))


def test_currency_without_price_is_validated_but_not_a_zero_price():
    item = extraction(
        price=FieldExtraction.unavailable(),
        currency=FieldExtraction.present("EUR"),
    )

    assert item.price.value is None
    assert item.price.status.value == "unavailable"

    with pytest.raises(ValueError):
        extraction(
            price=FieldExtraction.unavailable(),
            currency=FieldExtraction.present("eur"),
        )


def test_images_must_be_a_tuple_of_strings():
    with pytest.raises(TypeError, match="tuple"):
        extraction(images=FieldExtraction.present(["https://example.com/a.jpg"]))

    with pytest.raises(ValueError, match="image"):
        extraction(images=FieldExtraction.present(("",)))


def test_model_attributes_are_validated_and_sorted():
    item = extraction(
        model_attributes={
            "storage": FieldExtraction.present("256 GB"),
            "color": FieldExtraction.present("black"),
        }
    )

    assert list(item.model_attributes) == ["color", "storage"]

    with pytest.raises(TypeError, match="FieldExtraction"):
        extraction(model_attributes={"storage": "256 GB"})

    with pytest.raises(ValueError, match="non-empty"):
        extraction(model_attributes={"storage": FieldExtraction.present("")})


def test_unsupported_payload_value_is_rejected():
    with pytest.raises(TypeError, match="unsupported payload"):
        extraction(raw_payload={"object": object()})


def test_retailer_sku_must_be_non_empty():
    with pytest.raises(ValueError, match="retailer_sku"):
        extraction(retailer_sku="   ")


# --- Content fingerprint --------------------------------------------------


def test_fingerprint_field_set_is_explicit():
    assert "price" in FINGERPRINT_FIELDS
    assert "source_url" not in FINGERPRINT_FIELDS
    assert "observed_at" not in FINGERPRINT_FIELDS
    assert "raw_payload" not in FINGERPRINT_FIELDS


def test_fingerprint_is_deterministic():
    first = content_fingerprint(extraction())
    second = content_fingerprint(extraction())

    assert first == second
    assert len(first) == 64


def test_fingerprint_ignores_volatile_and_transport_fields():
    base = extraction()
    changed = extraction(
        source_url="https://example.com/other",
        observed_at=datetime(2026, 2, 2, tzinfo=UTC),
        raw_payload={"different": True},
    )

    assert content_fingerprint(base) == content_fingerprint(changed)


def test_fingerprint_is_independent_of_mapping_insertion_order():
    first = extraction(
        model_attributes={
            "storage": FieldExtraction.present("256 GB"),
            "color": FieldExtraction.present("black"),
        }
    )
    second = extraction(
        model_attributes={
            "color": FieldExtraction.present("black"),
            "storage": FieldExtraction.present("256 GB"),
        }
    )

    assert content_fingerprint(first) == content_fingerprint(second)


def test_fingerprint_changes_with_content_and_state():
    base = extraction()

    assert content_fingerprint(base) != content_fingerprint(
        extraction(title=FieldExtraction.present("Other title"))
    )
    assert content_fingerprint(base) != content_fingerprint(
        extraction(title=FieldExtraction.missing())
    )
    assert content_fingerprint(base) != content_fingerprint(
        extraction(price=FieldExtraction.present(Money(Decimal("200.00"), "MAD")))
    )


def test_decimal_scale_does_not_change_the_fingerprint():
    first = extraction(price=FieldExtraction.present(Money(Decimal("1.0"), "MAD")))
    second = extraction(price=FieldExtraction.present(Money(Decimal("1.00"), "MAD")))

    assert content_fingerprint(first) == content_fingerprint(second)


def test_unicode_is_normalized_for_fingerprinting():
    composed = extraction(title=FieldExtraction.present("café"))
    decomposed = extraction(title=FieldExtraction.present("cafe\u0301"))

    assert content_fingerprint(composed) == content_fingerprint(decomposed)


def test_content_document_contains_every_fingerprint_field():
    document = extraction_content_document(extraction())

    assert set(document) == set(FINGERPRINT_FIELDS)


def test_unsupported_fingerprint_values_are_rejected():
    with pytest.raises(TypeError, match="unsupported fingerprint"):
        _tagged(object())

    with pytest.raises(TypeError, match="unsupported fingerprint"):
        _tagged(datetime(2026, 1, 1, tzinfo=UTC))


# --- Adapter protocol -----------------------------------------------------


class DummyAdapter:
    slug = "dummy"

    async def search(self, criteria, *, limit):
        return ()

    async def fetch(self, hit):
        raise NotImplementedError


class MissingSlug:
    async def search(self, criteria, *, limit):
        return ()

    async def fetch(self, hit):
        raise NotImplementedError


def test_adapter_protocol_is_structural():
    assert isinstance(DummyAdapter(), RetailerAdapter)
    assert not isinstance(MissingSlug(), RetailerAdapter)
