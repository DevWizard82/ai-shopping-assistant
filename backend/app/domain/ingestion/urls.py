"""Deterministic URL canonicalization and identity keys.

This module is pure: no HTTP client, no database, no product identity.
"""

from __future__ import annotations

import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

__all__ = ["TRACKING_PARAMETERS", "canonicalize_url", "url_identity_key"]

TRACKING_PARAMETERS = frozenset(
    {
        "dclid",
        "fbclid",
        "gclid",
        "igshid",
        "mc_cid",
        "mc_eid",
        "msclkid",
        "yclid",
        "_ga",
    }
)

_DEFAULT_PORTS = {"http": 80, "https": 443}


def _is_tracking(parameter: str) -> bool:
    name = parameter.casefold()
    return name.startswith("utm_") or name in TRACKING_PARAMETERS


def canonicalize_url(url: str) -> str:
    """Return a deterministic canonical HTTP(S) URL.

    Lowercases scheme and host, drops default ports, credentials, fragments
    and known tracking parameters, sorts query parameters, and removes a
    trailing slash (except the root path). Meaningful query parameters and
    duplicates are preserved.
    """
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")

    parsed = urlsplit(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        raise ValueError("only http and https URLs are supported")
    if not parsed.netloc:
        raise ValueError("url must include a host")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("url must not contain credentials")

    host = parsed.hostname
    if not host:
        raise ValueError("url must include a host")
    host = host.lower()

    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("url has an invalid port") from exc
    if port == _DEFAULT_PORTS[scheme]:
        port = None

    if ":" in host and not host.startswith("["):
        netloc = f"[{host}]"
    elif host.replace(".", "").isdigit():
        netloc = host
    else:
        netloc = host.encode("idna").decode("ascii")
    if port is not None:
        netloc = f"{netloc}:{port}"

    path = parsed.path or "/"
    if path != "/":
        path = path.rstrip("/") or "/"

    pairs = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not _is_tracking(key)
    ]
    pairs.sort()
    query = urlencode(pairs, doseq=True)

    return urlunsplit((scheme, netloc, path, query, ""))


def url_identity_key(url: str) -> str:
    """SHA-256 of the canonical URL. Listing identity, never product identity."""
    canonical = canonicalize_url(url)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
