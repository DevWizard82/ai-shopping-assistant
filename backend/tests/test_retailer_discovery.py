from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.agents.intent import ShoppingIntent, classify_shopping_request
from app.domain.ingestion.search import SearchCriteria, SearchHit
from app.integrations.retailer.registry import AdapterRegistry
from app.services.retailer_discovery import (
    RetailerDiscoveryService,
    _constraint_evidence,
)


class FakeAdapter:
    def __init__(self, slug: str, categories: set[str]):
        self.slug = slug
        self.supported_categories = frozenset(categories)

    async def search(self, criteria: SearchCriteria, *, limit: int):
        return [SearchHit(url=f"https://{self.slug}.example/products/item")]

    async def fetch(self, hit: SearchHit):
        raise AssertionError("This test replaces the retailer search boundary.")


def _retailer(slug: str):
    return SimpleNamespace(
        id=uuid4(),
        name=slug.title(),
        adapter_slug=slug,
    )


@pytest.mark.parametrize(
    "query",
    ["What is Bluetooth?", "Search my saved catalogue for a mouse"],
)
async def test_discovery_service_rejects_non_discovery_intent(session_factory, query):
    request = classify_shopping_request(query)
    assert request.intent is not ShoppingIntent.DISCOVERY

    service = RetailerDiscoveryService(
        session_factory,
        AdapterRegistry({}),
        cache=SimpleNamespace(),
    )
    with pytest.raises(PermissionError):
        await service.discover(request)


async def test_unsupported_category_is_reported_without_searching_retailers(
    session_factory,
):
    registry = AdapterRegistry(
        {"ultrapc": FakeAdapter("ultrapc", {"electronics.peripherals"})}
    )
    service = RetailerDiscoveryService(
        session_factory,
        registry,
        cache=SimpleNamespace(),
    )

    output = await service.discover(
        classify_shopping_request("Best office chair under 2000 MAD")
    )

    assert output["status"] == "unsupported"
    assert output["selected_retailers"] == []
    assert output["registered_adapters"] == ["ultrapc"]
    assert output["ingestion_status"] == "not_attempted"


async def test_category_selection_skips_irrelevant_retailers(
    session_factory, monkeypatch
):
    registry = AdapterRegistry(
        {
            "ultrapc": FakeAdapter(
                "ultrapc",
                {"electronics.peripherals", "electronics.ssd"},
            ),
            "ikea": FakeAdapter("ikea", {"home.furniture"}),
        }
    )
    service = RetailerDiscoveryService(
        session_factory,
        registry,
        cache=SimpleNamespace(),
    )
    monkeypatch.setattr(
        service,
        "_active_retailers",
        lambda: _async_result([_retailer("ultrapc"), _retailer("ikea")]),
    )
    calls = []

    async def fake_search(retailer, adapter, request, *, limit):
        calls.append(retailer.adapter_slug)
        return {
            "retailer": retailer.name,
            "retailer_slug": retailer.adapter_slug,
            "status": "completed",
            "error": None,
            "results": [],
            "ingestion_status": "not_applicable",
        }

    monkeypatch.setattr(service, "_search_retailer", fake_search)

    output = await service.discover(
        classify_shopping_request("Quiet ergonomic Bluetooth mouse under 1200 MAD")
    )

    assert calls == ["ultrapc"]
    assert output["selected_retailers"] == ["ultrapc"]
    assert output["registered_adapters"] == ["ikea", "ultrapc"]


async def test_retailer_failure_does_not_discard_other_source_backed_results(
    session_factory, monkeypatch
):
    registry = AdapterRegistry(
        {
            "retailer-a": FakeAdapter("retailer-a", {"electronics.peripherals"}),
            "retailer-b": FakeAdapter("retailer-b", {"electronics.peripherals"}),
        }
    )
    retailers = [_retailer("retailer-a"), _retailer("retailer-b")]
    service = RetailerDiscoveryService(
        session_factory,
        registry,
        cache=SimpleNamespace(),
    )
    monkeypatch.setattr(
        service,
        "_active_retailers",
        lambda: _async_result(retailers),
    )

    async def fake_search(retailer, adapter, request, *, limit):
        if retailer.adapter_slug == "retailer-a":
            raise RuntimeError("offline")
        return {
            "retailer": retailer.name,
            "retailer_slug": retailer.adapter_slug,
            "status": "completed",
            "error": None,
            "results": [
                {
                    "title": "Source-backed mouse",
                    "source_url": "https://retailer-b.example/products/mouse",
                    "listing_id": None,
                }
            ],
            "ingestion_status": "failed",
        }

    monkeypatch.setattr(service, "_search_retailer", fake_search)

    output = await service.discover(classify_shopping_request("Find a mouse"))

    assert output["status"] == "partial"
    assert output["retailers"][0]["status"] == "failed"
    assert output["results"][0]["source_url"] == (
        "https://retailer-b.example/products/mouse"
    )
    assert output["ingestion_status"] == "failed"


def test_constraints_require_source_evidence_and_respect_budget():
    request = classify_shopping_request(
        "Quiet ergonomic Bluetooth mouse under 1200 MAD"
    )
    constraints, budget_match = _constraint_evidence(
        request,
        "Quiet ergonomic mouse",
        {"connectivity": "Bluetooth", "click noise": "quiet"},
        Decimal(999),
        "MAD",
    )

    assert constraints == {
        "bluetooth": "verified",
        "ergonomic": "verified",
        "quiet_clicks": "verified",
        "maximum_price": "within_budget",
    }
    assert budget_match is True


def _async_result(value):
    async def result():
        return value

    return result()
