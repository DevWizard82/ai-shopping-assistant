from uuid import UUID

import pytest

from app.api.mappers.normalization import normalization_result_to_read
from app.domain.normalization.attribute_values import AttributeKey
from app.schemas.normalization import NormalizationResultRead
from app.services.normalization import NormalizationResult

PRODUCT_ID = UUID("12345678-1234-5678-1234-567812345678")
LISTING_ID = UUID("87654321-4321-8765-4321-876543218765")


def make_result(**overrides) -> NormalizationResult:
    data = {
        "product_id": PRODUCT_ID,
        "generation": 3,
        "rules_rank": 2,
        "normalization_version": "1",
        "attribute_keys": (AttributeKey("brand"), AttributeKey("storage")),
        "gtin_claim_count": 1,
        "mpn_claim_count": 2,
        "rejected_identifier_count": 3,
        "listing_ids": (LISTING_ID,),
    }
    data.update(overrides)
    return NormalizationResult(**data)


def test_every_field_maps():
    read = normalization_result_to_read(make_result())

    assert read.product_id == PRODUCT_ID
    assert read.generation == 3
    assert read.rules_rank == 2
    assert read.normalization_version == "1"
    assert read.attribute_keys == ["brand", "storage"]
    assert read.gtin_claim_count == 1
    assert read.mpn_claim_count == 2
    assert read.rejected_identifier_count == 3
    assert read.listing_ids == [LISTING_ID]


def test_uuid_values_stay_uuid_in_python_mode_and_json_mode():
    read = normalization_result_to_read(make_result())

    dumped = read.model_dump()
    assert isinstance(dumped["product_id"], UUID)
    assert isinstance(dumped["listing_ids"][0], UUID)

    json_dumped = read.model_dump(mode="json")
    assert json_dumped["product_id"] == str(PRODUCT_ID)
    assert json_dumped["listing_ids"] == [str(LISTING_ID)]


def test_empty_collections_serialize_as_empty_lists():
    read = normalization_result_to_read(make_result(attribute_keys=(), listing_ids=()))

    assert read.attribute_keys == []
    assert read.listing_ids == []


def test_json_round_trip():
    read = normalization_result_to_read(make_result())

    restored = NormalizationResultRead.model_validate_json(read.model_dump_json())

    assert restored == read


def test_wrong_domain_type_fails_explicitly():
    with pytest.raises(TypeError, match="NormalizationResult"):
        normalization_result_to_read("result")
