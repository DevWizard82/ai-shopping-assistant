"""Unit tests for NextLevelPCAdapter.

These tests use saved fixtures to verify parsing, deduplication, and adapter
integration without making live HTTP requests.
"""
import sys
sys.path.insert(0, '/home/anasb/Projects/ai-shopping-assistant/backend')

import pytest
from unittest.mock import AsyncMock, MagicMock
from decimal import Decimal

from app.domain.ingestion.search import SearchCriteria, SearchHit
from app.domain.normalization.text import NormalizedText
from app.integrations.retailer.adapters.nextlevelpc import NextLevelPCAdapter
from app.domain.ingestion.extraction import FieldExtraction, FieldStatus
from app.domain.money import Money
from datetime import datetime, timezone


@pytest.fixture
def adapter():
    """Return a fresh NextLevelPCAdapter instance."""
    return NextLevelPCAdapter()


@pytest.fixture
def mock_json_response_page1():
    """Mock JSON response from page 1 of search results."""
    return {
        "rendered_products_top": "",
        "products": [
            {
                "name": "PC Gamer NextLevelPC Édition Cooler Master Core i7 14700KF/32GB DDR5/1TB SSD/RTX5070",
                "price": "33 073,00 MAD",
                "price_amount": 33073.0,
                "url": "https://www.nextlevelpc.ma/intel-core-i7/12914-pc-gamer-nextlevelpc-edition-cooler-master-core-i7-14700kf-32gb-ddr5-1tb-ssd-rtx5070.html",
                "id_product": 12914,
                "manufacturer_name": "NextLevelPC",
                "category_name": "Intel Core i7",
                "link": "https://www.nextlevelpc.ma/intel-core-i7/12914-pc-gamer-nextlevelpc-edition-cooler-master-core-i7-14700kf-32gb-ddr5-1tb-ssd-rtx5070.html",
                "canonical_url": "https://www.nextlevelpc.ma/intel-core-i7/12914-pc-gamer-nextlevelpc-edition-cooler-master-core-i7-14700kf-32gb-ddr5-1tb-ssd-rtx5070.html",
                "labels": {"tax_short": "TTC"},
                "main_variants": [],
                "unit_price": "",
                "reference": "",
                "active": True,
                "description_short": "",
                "link_rewrite": "",
                "position": 1,
                "rate": 1,
                "tax_name": "TTC",
                "cover": {},
                "has_discount": False,
                "discount_type": 0,
                "discount_percentage": 0,
                "discount_percentage_absolute": 0,
                "discount_amount": 0,
                "regular_price_amount": 33073.0,
            },
            {
                "name": "PC Gamer NextLevelPC Édition Cooler Master Core i5 14400F/32GB/1TB SSD/RTX5060",
                "price": "18 091,00 MAD",
                "price_amount": 18091.0,
                "url": "https://www.nextlevelpc.ma/intel-core-i5/12913-pc-gamer-nextlevelpc-edition-cooler-master-core-i5-14400f-32gb-1tb-ssd-rtx5060.html",
                "id_product": 12913,
                "manufacturer_name": "NextLevelPC",
                "category_name": "Intel Core i5",
                "link": "https://www.nextlevelpc.ma/intel-core-i5/12913-pc-gamer-nextlevelpc-edition-cooler-master-core-i5-14400f-32gb-1tb-ssd-rtx5060.html",
                "canonical_url": "https://www.nextlevelpc.ma/intel-core-i5/12913-pc-gamer-nextlevelpc-edition-cooler-master-core-i5-14400f-32gb-1tb-ssd-rtx5060.html",
                "labels": {"tax_short": "TTC"},
                "main_variants": [],
                "unit_price": "",
                "reference": "",
                "active": True,
                "description_short": "",
                "link_rewrite": "",
                "position": 2,
                "rate": 1,
                "tax_name": "TTC",
                "cover": {},
                "has_discount": False,
                "discount_type": 0,
                "discount_percentage": 0,
                "discount_percentage_absolute": 0,
                "discount_amount": 0,
                "regular_price_amount": 18091.0,
            },
            {
                "name": "Cooler Master MasterBox K500 ARGB",
                "price": "999,00 MAD",
                "price_amount": 999.0,
                "url": "https://www.nextlevelpc.ma/les-moyennes-tours/3859-cooler-master-masterbox-k500-argb.html",
                "id_product": 3859,
                "manufacturer_name": "Cooler Master",
                "category_name": "Les moyennes tours",
                "link": "https://www.nextlevelpc.ma/les-moyennes-tours/3859-cooler-master-masterbox-k500-argb.html",
                "canonical_url": "https://www.nextlevelpc.ma/les-moyennes-tours/3859-cooler-master-masterbox-k500-argb.html",
                "labels": {"tax_short": "TTC"},
                "main_variants": [],
                "unit_price": "",
                "reference": "",
                "active": True,
                "description_short": "",
                "link_rewrite": "",
                "position": 3,
                "rate": 1,
                "tax_name": "TTC",
                "cover": {},
                "has_discount": False,
                "discount_type": 0,
                "discount_percentage": 0,
                "discount_percentage_absolute": 0,
                "discount_amount": 0,
                "regular_price_amount": 999.0,
            },
        ],
    }


@pytest.fixture
def mock_json_response_page2():
    """Mock JSON response from page 2 (duplicate product IDs to test deduplication)."""
    return {
        "rendered_products_top": "",
        "products": [
            {
                "name": "Duplicate Product",
                "price": "5 000,00 MAD",
                "price_amount": 5000.0,
                "url": "https://www.nextlevelpc.ma/duplicate-product/12914-duplicate.html",
                "id_product": 12914,  # Same ID as first product - should be deduplicated
                "manufacturer_name": "Duplicate",
                "category_name": "Duplicate",
                "link": "https://www.nextlevelpc.ma/duplicate-product/12914-duplicate.html",
                "canonical_url": "https://www.nextlevelpc.ma/duplicate-product/12914-duplicate.html",
                "labels": {"tax_short": "TTC"},
                "main_variants": [],
                "unit_price": "",
                "reference": "",
                "active": True,
                "description_short": "",
                "link_rewrite": "",
                "position": 4,
                "rate": 1,
                "tax_name": "TTC",
                "cover": {},
                "has_discount": False,
                "discount_type": 0,
                "discount_percentage": 0,
                "discount_percentage_absolute": 0,
                "discount_amount": 0,
                "regular_price_amount": 5000.0,
            }
        ],
    }


@pytest.fixture
def mock_html_response():
    """Mock HTML response for product detail page."""
    return """
<!DOCTYPE html>
<html>
<head>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "PC Gamer NextLevelPC Édition Cooler Master Core i7 14700KF/32GB DDR5/1TB SSD/RTX5070",
        "brand": {
            "@type": "Organization",
            "name": "NextLevelPC"
        },
        "offers": {
            "@type": "Offer",
            "price": 33073.00,
            "priceCurrency": "MAD",
            "availability": "https://schema.org/InStock"
        }
    }
    </script>
</head>
<body>
    <h1 class="product-name">PC Gamer NextLevelPC Édition Cooler Master Core i7 14700KF/32GB DDR5/1TB SSD/RTX5070</h1>
    <div class="price">33 073,00 MAD</div>
    <div class="brand">NextLevelPC</div>
    <img src="https://www.nextlevelpc.ma/images/product1.jpg" alt="Product 1">
    <img src="https://www.nextlevelpc.ma/images/product2.jpg" alt="Product 2">
</body>
</html>
    """


@pytest.mark.asyncio
async def test_adapter_search_extraction(adapter, mock_json_response_page1):
    """Test that adapter.search correctly extracts products from JSON response."""
    # Mock httpx.AsyncClient.get to return our fixture response
    original_client = adapter._client if hasattr(adapter, '_client') else None
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.headers = {"content-type": "application/json"}
    mock_response.json.return_value = mock_json_response_page1
    mock_client.get.return_value = mock_response

    adapter._client = mock_client

    try:
        criteria = SearchCriteria(
            query=NormalizedText("cooler master"),
            category=None,
            brand=None,
        )

        hits = await adapter.search(criteria, limit=100)

        assert len(hits) == 3, f"Expected 3 hits, got {len(hits)}"

        # Check first hit
        hit0 = hits[0]
        assert hit0.url == "https://www.nextlevelpc.ma/intel-core-i7/12914-pc-gamer-nextlevelpc-edition-cooler-master-core-i7-14700kf-32gb-ddr5-1tb-ssd-rtx5070.html"
        assert hit0.retailer_sku == "12914"

        # Check second hit
        hit1 = hits[1]
        assert hit1.url == "https://www.nextlevelpc.ma/intel-core-i5/12913-pc-gamer-nextlevelpc-edition-cooler-master-core-i5-14400f-32gb-1tb-ssd-rtx5060.html"
        assert hit1.retailer_sku == "12913"

        # Check third hit
        hit2 = hits[2]
        assert hit2.url == "https://www.nextlevelpc.ma/les-moyennes-tours/3859-cooler-master-masterbox-k500-argb.html"
        assert hit2.retailer_sku == "3859"

        print("PASS: adapter.search correctly extracts products")
    finally:
        if original_client:
            adapter._client = original_client
        else:
            delattr(adapter, '_client')


@pytest.mark.asyncio
async def test_adapter_search_deduplication(adapter, mock_json_response_page1, mock_json_response_page2):
    """Test that adapter.search correctly deduplicates products across pages."""
    # Mock httpx.AsyncClient.get to return different responses for different pages
    original_client = adapter._client if hasattr(adapter, '_client') else None
    mock_client = AsyncMock()

    responses = {
        "page=1": MagicMock(
            status_code=200,
            headers={"content-type": "application/json"},
            json=lambda: mock_json_response_page1,
        ),
        "page=2": MagicMock(
            status_code=200,
            headers={"content-type": "application/json"},
            json=lambda: mock_json_response_page2,
        ),
    }

    def side_effect(url, params=None, headers=None):
        page_param = params.get('page') if params else 1
        if page_param == 1:
            return responses["page=1"]
        elif page_param == 2:
            return responses["page=2"]
        else:
            # No more pages - return empty
            empty = MagicMock()
            empty.status_code = 200
            empty.headers = {"content-type": "application/json"}
            empty.json.return_value = {"products": []}
            return empty

    mock_client.get.side_effect = side_effect
    adapter._client = mock_client

    try:
        criteria = SearchCriteria(
            query=NormalizedText("cooler master"),
            category=None,
            brand=None,
        )

        hits = await adapter.search(criteria, limit=10)

        # Should have only 3 unique products (duplicate product on page 2 has same ID as page 1)
        assert len(hits) == 3, f"Expected 3 unique hits after deduplication, got {len(hits)}"

        # Verify that no duplicate URLs exist
        urls = [hit.url for hit in hits]
        assert len(urls) == len(set(urls)), "Duplicate URLs found"

        print("PASS: adapter.search correctly deduplicates products across pages")
    finally:
        if original_client:
            adapter._client = original_client
        else:
            delattr(adapter, '_client')


@pytest.mark.asyncio
async def test_adapter_fetch_with_json_ld(adapter, mock_html_response):
    """Test that adapter.fetch correctly extracts details from HTML with JSON-LD."""
    # Mock httpx.AsyncClient.get to return our fixture HTML response
    original_client = adapter._client if hasattr(adapter, '_client') else None
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.headers = {"content-type": "text/html; charset=utf-8"}
    mock_response.text = mock_html_response
    mock_client.get.return_value = mock_response

    adapter._client = mock_client

    try:
        # Create a hit for the product
        hit = SearchHit(
            url="https://www.nextlevelpc.ma/intel-core-i7/12914-pc-gamer-nextlevelpc-edition-cooler-master-core-i7-14700kf-32gb-ddr5-1tb-ssd-rtx5070.html",
            retailer_sku="12914",
        )

        extraction = await adapter.fetch(hit)

        assert extraction.source_url == hit.url
        assert extraction.retailer_sku == "12914"
        assert extraction.title.status == FieldStatus.PRESENT
        assert extraction.title.value == "PC Gamer NextLevelPC Édition Cooler Master Core i7 14700KF/32GB DDR5/1TB SSD/RTX5070"
        assert extraction.brand.status == FieldStatus.PRESENT
        assert extraction.brand.value == "NextLevelPC"
        assert extraction.price.status == FieldStatus.PRESENT
        assert extraction.price.value == Money(amount=Decimal("33073.00"), currency="MAD")
        assert extraction.currency.status == FieldStatus.PRESENT
        assert extraction.currency.value == "MAD"
        assert extraction.availability.status == FieldStatus.PRESENT
        assert extraction.images.status == FieldStatus.PRESENT
        assert len(extraction.images.value) == 2
        assert extraction.raw_payload == {"search_url": "https://www.nextlevelpc.ma/recherche", "detail_url": hit.url, "hit_url": hit.url}

        print("PASS: adapter.fetch correctly extracts details from HTML with JSON-LD")
    finally:
        if original_client:
            adapter._client = original_client
        else:
            delattr(adapter, '_client')


@pytest.mark.asyncio
async def test_adapter_fetch_with_present_price():
    """Test adapter.fetch when price is PRESENT."""
    adapter = NextLevelPCAdapter()

    # Mock httpx.AsyncClient.get to return a response with JSON price
    original_client = adapter._client if hasattr(adapter, '_client') else None
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.headers = {"content-type": "text/html; charset=utf-8"}
    mock_response.text = '<html><script type="application/ld+json">{"@type": "Product", "name": "Test", "offers": {"price": 5000, "priceCurrency": "MAD"}}</script></html>'
    mock_client.get.return_value = mock_response

    adapter._client = mock_client

    try:
        hit = SearchHit(
            url="https://www.nextlevelpc.ma/test-product.html",
            retailer_sku="test123",
        )

        extraction = await adapter.fetch(hit)

        # Verify price handling
        assert extraction.price.status == FieldStatus.PRESENT
        assert extraction.price.value.amount == Decimal("5000.00")
        assert extraction.price.value.currency == "MAD"
        assert extraction.currency.status == FieldStatus.PRESENT
        assert extraction.currency.value == "MAD"

        print("PASS: adapter.fetch correctly handles PRESENT price")
    finally:
        if original_client:
            adapter._client = original_client
        else:
            delattr(adapter, '_client')


@pytest.mark.asyncio
async def test_adapter_search_limit_validation(adapter):
    """Test that adapter.search respects the limit parameter."""
    # Mock httpx.AsyncClient.get to return minimal response
    original_client = adapter._client if hasattr(adapter, '_client') else None
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.headers = {"content-type": "application/json"}
    mock_response.json.return_value = {"products": [
        {
            "name": "Product 1",
            "price": "1 000,00 MAD",
            "price_amount": 1000.0,
            "url": "https://www.nextlevelpc.ma/product1.html",
            "id_product": 1,
            "manufacturer_name": "Test",
        },
        {
            "name": "Product 2",
            "price": "2 000,00 MAD",
            "price_amount": 2000.0,
            "url": "https://www.nextlevelpc.ma/product2.html",
            "id_product": 2,
            "manufacturer_name": "Test",
        },
    ]}
    mock_client.get.return_value = mock_response

    adapter._client = mock_client

    try:
        criteria = SearchCriteria(
            query=NormalizedText("test"),
            category=None,
            brand=None,
        )

        # Test limit less than available products
        hits = await adapter.search(criteria, limit=1)
        assert len(hits) == 1

        # Test limit equal to available products
        hits = await adapter.search(criteria, limit=2)
        assert len(hits) == 2

        # Test limit greater than available products (should return all)
        hits = await adapter.search(criteria, limit=5)
        assert len(hits) == 2

        # Test invalid limit (less than 1)
        try:
            await adapter.search(criteria, limit=0)
            assert False, "Should have raised ValueError for limit=0"
        except ValueError as e:
            assert "limit must be between 1 and 100" in str(e)

        # Test limit exceeding max (100)
        try:
            await adapter.search(criteria, limit=101)
            assert False, "Should have raised ValueError for limit=101"
        except ValueError as e:
            assert "limit must be between 1 and 100" in str(e)

        print("PASS: adapter.search correctly validates and respects limit parameter")
    finally:
        if original_client:
            adapter._client = original_client
        else:
            delattr(adapter, '_client')


@pytest.mark.asyncio
async def test_adapter_search_invalid_query(adapter):
    """Test that SearchCriteria rejects empty queries."""
    with pytest.raises(ValueError, match="query must not be empty"):
        SearchCriteria(
            query=NormalizedText(""),
            category=None,
            brand=None,
        )


def test_adapter_slug(adapter):
    """Test that adapter has correct slug."""
    assert adapter.slug == "nextlevelpc"
    print("PASS: adapter has correct slug")


if __name__ == "__main__":
    # Run tests
    import asyncio

    # Test adapter slug
    adapter = NextLevelPCAdapter()
    test_adapter_slug(adapter)

    # Test adapter search extraction
    import pytest
    asyncio.run(test_adapter_search_extraction(adapter, mock_json_response_page1))

    # Test adapter search deduplication
    asyncio.run(test_adapter_search_deduplication(adapter, mock_json_response_page1, mock_json_response_page2))

    # Test adapter fetch with JSON-LD
    asyncio.run(test_adapter_fetch_with_json_ld(adapter, mock_html_response))

    # Test adapter fetch with present price
    asyncio.run(test_adapter_fetch_with_present_price())

    # Test adapter search limit validation
    asyncio.run(test_adapter_search_limit_validation(adapter))

    # Test adapter search invalid query
    asyncio.run(test_adapter_search_invalid_query(adapter))

    print("\n✅ All adapter tests passed!")
