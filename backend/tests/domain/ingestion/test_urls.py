import pytest

from app.domain.ingestion.urls import canonicalize_url, url_identity_key


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "HTTPS://Example.COM:443/Path/?utm_source=x&b=2&a=1#frag",
            "https://example.com/Path?a=1&b=2",
        ),
        ("http://Example.com:80", "http://example.com/"),
        ("https://example.com:8443/a/", "https://example.com:8443/a"),
        ("https://example.com/a?b=2&a=1&a=2", "https://example.com/a?a=1&a=2&b=2"),
        (
            "https://example.com/a?ref=keep&fbclid=drop",
            "https://example.com/a?ref=keep",
        ),
        ("https://192.168.0.1:443/x", "https://192.168.0.1/x"),
        ("http://[::1]:8080/x#f", "http://[::1]:8080/x"),
        ("https://Exämple.com/", "https://xn--exmple-cua.com/"),
        ("https://example.com/", "https://example.com/"),
    ],
)
def test_canonicalization(raw, expected):
    assert canonicalize_url(raw) == expected


def test_duplicate_query_parameters_are_preserved():
    canonical = canonicalize_url("https://example.com/?a=2&a=1")

    assert canonical == "https://example.com/?a=1&a=2"


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not-a-url",
        "ftp://example.com/file",
        "https://user:password@example.com/",
        "https://",
        "https://example.com:not-a-port/",
    ],
)
def test_malformed_or_unsupported_urls(url):
    with pytest.raises(ValueError):
        canonicalize_url(url)


def test_identity_key_is_deterministic_and_canonicalization_sensitive():
    first = url_identity_key("HTTPS://Example.com/p?utm_source=x&a=1")
    second = url_identity_key("https://example.com/p?a=1")
    different = url_identity_key("https://example.com/p?a=2")

    assert first == second
    assert first != different
    assert len(first) == 64
