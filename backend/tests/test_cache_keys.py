import uuid

import pytest

from app.cache import keys

PRODUCT_ID = uuid.UUID("12345678-1234-5678-1234-567812345678")
LISTING_ID = uuid.UUID("87654321-4321-8765-4321-876543218765")


def test_keys_are_versioned_namespaced_and_isolated():
    product_key = keys.product_item(PRODUCT_ID)
    listing_key = keys.listing_item(LISTING_ID)

    assert product_key == f"v1:products:item:{PRODUCT_ID}"
    assert product_key.startswith(keys.PRODUCT_ITEM_PREFIX)
    assert listing_key.startswith(keys.LISTING_PREFIX)
    assert not product_key.startswith(keys.LISTING_PREFIX)
    assert not listing_key.startswith(keys.PRODUCT_PREFIX)
    assert keys.product_item(PRODUCT_ID) != keys.product_item(LISTING_ID)


def test_ids_are_canonicalized_but_invalid_ids_are_rejected():
    assert keys.product_item(str(PRODUCT_ID).upper()) == keys.product_item(PRODUCT_ID)

    for invalid in ("", "../../etc/passwd", "not-a-uuid", "1234:5678"):
        with pytest.raises(ValueError):
            keys.product_item(invalid)


def test_list_keys_include_every_paging_parameter():
    assert keys.product_list(skip=0, limit=20) != keys.product_list(skip=20, limit=20)
    assert keys.product_list(skip=0, limit=20) != keys.product_list(skip=0, limit=10)

    key = keys.listing_list(skip=40, limit=5)
    assert "skip=40" in key
    assert "limit=5" in key
    assert key.startswith(keys.LISTING_LIST_PREFIX)


@pytest.mark.parametrize(
    ("skip", "limit"),
    [(-1, 20), (0, 0), (0, -5), (True, 20)],
)
def test_invalid_paging_parameters_are_rejected(skip, limit):
    with pytest.raises(ValueError):
        keys.product_list(skip=skip, limit=limit)


def test_retailer_list_includes_active_filter():
    active = keys.retailer_list(active_only=True)
    inactive = keys.retailer_list(active_only=False)

    assert active != inactive
    assert "active=1" in active
    assert "active=0" in inactive
    assert active.startswith(keys.RETAILER_LIST_PREFIX)


def test_search_query_normalization_is_case_and_whitespace_insensitive():
    normalized = keys.normalize_search_query("  iPhone   15   Pro ")

    assert normalized == "iphone 15 pro"
    assert keys.listing_search("  iPhone   15   Pro ") == keys.listing_search(
        "iphone 15 pro"
    )


def test_search_query_is_normalized_hashed_and_bounded():
    query = "  Wireless   Headphones " * 50
    key = keys.listing_search(query, limit=10)

    assert key.startswith(keys.LISTING_SEARCH_PREFIX)
    assert "wireless" not in key
    assert "headphones" not in key
    assert len(key) <= keys.MAX_KEY_LENGTH
    assert len(keys.normalize_search_query(query)) == keys.MAX_SEARCH_QUERY_LENGTH


def test_search_query_is_truncated_before_hashing():
    long_query = "x" * 500
    same_prefix = "x" * keys.MAX_SEARCH_QUERY_LENGTH + "different tail"

    assert keys.listing_search(long_query) == keys.listing_search(same_prefix)


def test_search_keys_include_limit_and_differ_by_query():
    assert keys.listing_search("phone", limit=10) != keys.listing_search(
        "phone", limit=20
    )
    assert keys.listing_search("phone") != keys.listing_search("tablet")


@pytest.mark.parametrize("query", ["", "   ", "\n\t"])
def test_empty_search_query_is_rejected(query):
    with pytest.raises(ValueError):
        keys.normalize_search_query(query)
    with pytest.raises(ValueError):
        keys.listing_search(query)


def test_non_string_search_query_is_rejected():
    with pytest.raises(TypeError):
        keys.normalize_search_query(None)
