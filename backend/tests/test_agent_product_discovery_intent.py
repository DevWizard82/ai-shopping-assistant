import pytest

from app.agents.executor import (
    _explicitly_requests_retailer_discovery,
    _requests_product_discovery,
)
from app.agents.tools.ultrapc import _map_hardware_category


@pytest.mark.parametrize(
    "query",
    [
        "Quiet ergonomic Bluetooth mouse under 1200 MAD",
        "Find a mechanical keyboard",
        "Recommend wireless headphones",
        "Show me the best 1TB NVMe SSD",
        "I need a gaming laptop below 15000 DHS",
        "Compare 27 inch monitors",
    ],
)
def test_generic_supported_product_requests_enable_discovery(query):
    assert _requests_product_discovery(query) is True


@pytest.mark.parametrize(
    "query",
    [
        "What is Bluetooth?",
        "Explain how an SSD works",
        "Find a good restaurant under 200 MAD",
        "Tell me about computer mice",
        "What is the difference between RAM and storage?",
        "",
    ],
)
def test_non_shopping_or_unsupported_requests_do_not_enable_discovery(query):
    assert _requests_product_discovery(query) is False


@pytest.mark.parametrize(
    "query",
    [
        "Search UltraPC for a quiet mouse",
        "Find this on a retailer website",
        "Browse stores for a 1TB SSD",
    ],
)
def test_explicit_retailer_discovery_remains_separate(query):
    assert _explicitly_requests_retailer_discovery(query) is True


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("mouse", "electronics.peripherals"),
        ("mice", "electronics.peripherals"),
        ("keyboard", "electronics.peripherals"),
        ("headset", "electronics.peripherals"),
        ("headphones", "electronics.peripherals"),
        ("webcam", "electronics.peripherals"),
        ("speaker", "electronics.peripherals"),
        ("monitor", "electronics.monitor"),
        ("nvme ssd", "electronics.ssd"),
    ],
)
def test_ultrapc_category_mapping_supports_common_peripherals(category, expected):
    assert _map_hardware_category(category) == expected
