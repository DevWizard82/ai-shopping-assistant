import pytest

from app.integrations.retailer import (
    DEFAULT_ADAPTER_REGISTRY,
    AdapterRegistry,
    RetailerAdapter,
    UnsupportedRetailerError,
    resolve_adapter,
)


class FakeAdapter:
    slug = "fake"

    async def search(self, criteria, *, limit):
        return ()

    async def fetch(self, hit):
        raise NotImplementedError


def test_registry_resolves_the_registered_instance():
    adapter = FakeAdapter()
    registry = AdapterRegistry({"fake": adapter})

    assert registry.resolve("fake") is adapter
    assert resolve_adapter("fake", registry=registry) is adapter
    assert isinstance(adapter, RetailerAdapter)


def test_unsupported_slug_is_explicit():
    registry = AdapterRegistry({"fake": FakeAdapter()})

    with pytest.raises(UnsupportedRetailerError):
        registry.resolve("unknown")

    with pytest.raises(LookupError):
        resolve_adapter("unknown", registry=registry)


@pytest.mark.parametrize("slug", ["", "   ", None, 5])
def test_invalid_slugs_are_rejected(slug):
    registry = AdapterRegistry({"fake": FakeAdapter()})

    with pytest.raises(ValueError):
        registry.resolve(slug)


def test_registry_rejects_mismatched_or_invalid_adapters():
    with pytest.raises(ValueError, match="does not match"):
        AdapterRegistry({"other": FakeAdapter()})

    with pytest.raises(TypeError, match="RetailerAdapter"):
        AdapterRegistry({"fake": object()})

    with pytest.raises(ValueError, match="non-empty"):
        AdapterRegistry({"": FakeAdapter()})


def test_registry_is_read_only():
    registry = AdapterRegistry({"fake": FakeAdapter()})

    with pytest.raises(TypeError):
        registry.adapters["other"] = FakeAdapter()


def test_custom_registries_do_not_mutate_production_state():
    before = dict(DEFAULT_ADAPTER_REGISTRY.adapters)
    with pytest.raises(UnsupportedRetailerError):
        DEFAULT_ADAPTER_REGISTRY.resolve("fake")

    custom = AdapterRegistry({"fake": FakeAdapter()})

    assert custom.resolve("fake").slug == "fake"
    assert dict(DEFAULT_ADAPTER_REGISTRY.adapters) == before


def test_registry_requires_an_adapter_registry():
    with pytest.raises(TypeError, match="AdapterRegistry"):
        resolve_adapter("fake", registry={})
