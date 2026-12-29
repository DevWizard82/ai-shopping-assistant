from decimal import Decimal

import pytest

from app.agents.intent import (
    ShoppingIntent,
    classify_shopping_request,
)


@pytest.mark.parametrize(
    ("query", "category"),
    [
        ("mouse", "electronics.peripherals"),
        ("bluetooth mouse", "electronics.peripherals"),
        ("quiet ergonomic mouse", "electronics.peripherals"),
        ("wireless keyboard", "electronics.peripherals"),
        ("computer peripherals", "electronics.peripherals"),
        ("1 TB NVMe SSD", "electronics.ssd"),
        ("2 TB SSDs", "electronics.ssd"),
        ("32 GB RAM", "electronics.ram"),
        ("NVIDIA GPU", "electronics.gpu"),
        ("AMD CPU", "electronics.cpu"),
    ],
)
def test_product_requests_classify_for_retailer_discovery(query, category):
    request = classify_shopping_request(query)

    assert request.intent is ShoppingIntent.DISCOVERY
    assert request.category == category


def test_generic_product_discovery_does_not_require_a_retailer_name():
    request = classify_shopping_request(
        "Quiet ergonomic Bluetooth mouse under 1200 MAD"
    )

    assert request.intent is ShoppingIntent.DISCOVERY
    assert request.category == "electronics.peripherals"
    assert request.maximum_price == Decimal(1200)
    assert request.currency == "MAD"
    assert request.query == "Quiet ergonomic Bluetooth mouse"


@pytest.mark.parametrize(
    "query",
    [
        "Search my saved catalogue for a mouse",
        "Show products already in my wishlist",
    ],
)
def test_catalogue_only_requests_do_not_authorize_external_discovery(query):
    assert classify_shopping_request(query).intent is ShoppingIntent.CATALOGUE


@pytest.mark.parametrize(
    "query",
    [
        "What is Bluetooth?",
        "Explain mechanical keyboard switches",
        "What does ergonomic mean?",
    ],
)
def test_informational_requests_do_not_authorize_external_discovery(query):
    assert classify_shopping_request(query).intent is ShoppingIntent.INFORMATIONAL


def test_discovery_uses_validated_default_currency_when_request_omits_it():
    request = classify_shopping_request(
        "Ergonomic mouse under 1200",
        default_currency="mad",
    )

    assert request.maximum_price == Decimal(1200)
    assert request.currency == "MAD"


def test_furniture_is_identified_without_being_misclassified_as_hardware():
    request = classify_shopping_request("Best office chair under 2000 MAD")

    assert request.intent is ShoppingIntent.DISCOVERY
    assert request.category == "home.furniture"
