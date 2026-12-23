from dataclasses import FrozenInstanceError

import pytest

from app.domain.ingestion.fields import FieldExtraction, FieldStatus
from app.domain.ingestion.search import (
    MAX_SEARCH_LIMIT,
    SearchCriteria,
    SearchHit,
    validate_search_limit,
)
from app.domain.normalization.text import NormalizedText

# --- FieldExtraction ------------------------------------------------------


@pytest.mark.parametrize(
    "field",
    [
        FieldExtraction.present("value"),
        FieldExtraction.missing(),
        FieldExtraction.unavailable(),
        FieldExtraction.failed("parser error"),
    ],
)
def test_valid_field_states(field):
    assert isinstance(field.status, FieldStatus)


def test_present_requires_a_value_and_forbids_an_error():
    with pytest.raises(ValueError, match="requires a value"):
        FieldExtraction(FieldStatus.PRESENT)

    with pytest.raises(ValueError, match="must not carry"):
        FieldExtraction(FieldStatus.PRESENT, "value", "error")


@pytest.mark.parametrize(
    "status",
    [FieldStatus.MISSING, FieldStatus.UNAVAILABLE, FieldStatus.FAILED],
)
def test_non_present_states_forbid_values(status):
    with pytest.raises(ValueError, match="must not carry a value"):
        FieldExtraction(status, "value")


@pytest.mark.parametrize("status", [FieldStatus.MISSING, FieldStatus.UNAVAILABLE])
def test_non_failed_states_forbid_errors(status):
    with pytest.raises(ValueError, match="only FAILED"):
        FieldExtraction(status, error="error")


def test_failed_error_must_be_a_useful_string():
    with pytest.raises(ValueError, match="non-empty"):
        FieldExtraction(FieldStatus.FAILED, error="   ")

    with pytest.raises(ValueError, match="non-empty"):
        FieldExtraction(FieldStatus.FAILED, error=5)


def test_unknown_status_is_rejected():
    with pytest.raises(ValueError, match="unknown field status"):
        FieldExtraction("maybe")


def test_field_is_immutable():
    field = FieldExtraction.present("value")

    with pytest.raises(FrozenInstanceError):
        field.value = "changed"


# --- Search ---------------------------------------------------------------


def test_search_criteria_trims_constraints():
    criteria = SearchCriteria(
        query=NormalizedText("  Samsung S25 "),
        category="  electronics.smartphone ",
        brand=" Samsung ",
    )

    assert criteria.query.match_key == "samsung s 25"
    assert criteria.category == "electronics.smartphone"
    assert criteria.brand == "Samsung"


def test_search_criteria_rejects_empty_or_invalid_input():
    with pytest.raises(ValueError, match="must not be empty"):
        SearchCriteria(query=NormalizedText("   "))

    with pytest.raises(TypeError, match="NormalizedText"):
        SearchCriteria(query="Samsung")

    with pytest.raises(ValueError, match="category"):
        SearchCriteria(query=NormalizedText("phone"), category="   ")


def test_search_hit_validates_url_and_sku():
    hit = SearchHit("HTTPS://Example.com/product/?utm_source=x", "  SKU-1 ")
    assert hit.retailer_sku == "SKU-1"

    with pytest.raises(ValueError, match="http"):
        SearchHit("ftp://example.com/product")
    with pytest.raises(ValueError, match="retailer_sku"):
        SearchHit("https://example.com/product", "   ")


@pytest.mark.parametrize("limit", [1, MAX_SEARCH_LIMIT])
def test_valid_search_limits(limit):
    assert validate_search_limit(limit) == limit


@pytest.mark.parametrize("limit", [0, -1, MAX_SEARCH_LIMIT + 1])
def test_out_of_range_search_limits(limit):
    with pytest.raises(ValueError, match="between"):
        validate_search_limit(limit)


@pytest.mark.parametrize("limit", [True, 1.5, "10"])
def test_search_limit_types(limit):
    with pytest.raises(TypeError, match="int"):
        validate_search_limit(limit)
