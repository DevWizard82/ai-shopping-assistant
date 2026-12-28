"""UltraPC retailer adapter.

Searches https://www.ultrapc.ma/recherche?controller=search&s=<query>&page=<n>
using AJAX headers to receive JSON.  Extracts product names, prices in MAD,
absolute URLs and id_product values.

Permission to automate collection remains UNCONFIRMED.  This adapter is an
experimental, low-volume integration.  See README.md for the experimental
status disclaimer.
"""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal

import httpx
# Pydantic TypeError is not available in all versions; use built-in TypeError

from app.domain.ingestion.extraction import (
    FieldExtraction,
    FieldStatus,
    RetailerExtraction,
)
from app.domain.ingestion.search import SearchCriteria, SearchHit
from app.domain.money import Money
from app.integrations.retailer.base import RetailerAdapter

__all__ = ["UltraPCAdapter"]

SEARCH_URL = "https://www.ultrapc.ma/recherche"
MAX_PAGES = 5
JSON_HEADERS = {
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest",
}
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"

# Number formatting: Moroccan/French pattern uses space as thousands separator
# and comma as decimal separator, e.g. "33 073,00 MAD"
PRICE_PATTERN = re.compile(r"(\d[\d\s,])*(?:,(\d{2})|)")


def _parse_price_mad(raw: str | None) -> Decimal | None:
    """Parse a MAD price string like '33 073,00 MAD' into Decimal('33073.00').

    Returns None if the price cannot be parsed.
    """
    if not isinstance(raw, str) or not raw.strip():
        return None

    text = raw.strip()
    # Remove trailing " MAD" or "DH" or currency suffix
    mad_match = re.search(r"([\d\s.,]+)\s*MAD", text, re.IGNORECASE)
    if not mad_match:
        return None

    price_str = mad_match.group(1).strip()
    # Remove thousands separator (space)
    price_str = price_str.replace(" ", "")
    # Replace comma decimal with period
    price_str = price_str.replace(",", ".")

    try:
        return Decimal(price_str)
    except Exception:  # pragma: no cover - defensive
        return None


def _extract_price_from_product(product: dict) -> Decimal | None:
    """Extract price as Decimal from a product JSON payload.

    Preference order:
    1. ``price`` field — formatted string like "33 073,00 MAD".
    2. ``price_amount`` field — numeric, already in base units.
    """
    # Try the formatted price string first
    price_raw = product.get("price")
    price = _parse_price_mad(price_raw)
    if price is not None:
        return price

    # Fallback to the numeric price_amount
    price_amount = product.get("price_amount")
    if isinstance(price_amount, (int, float, Decimal)):
        return Decimal(str(price_amount))

    # Also check regular_price_amount if price_amount is absent
    regular = product.get("regular_price_amount")
    if isinstance(regular, (int, float, Decimal)):
        return Decimal(str(regular))

    return None


def _extract_from_json_product(product: dict) -> dict | None:
    """Extract a single product dict from the JSON API payload.

    Returns None if the product cannot be parsed.
    """
    name = product.get("name")
    price = _extract_price_from_product(product)
    url = product.get("url")
    product_id = product.get("id_product")
    manufacturer = product.get("manufacturer_name")

    if not name or not url or product_id is None:
        return None

    # Validate URL scheme and hostname
    if not url.startswith("https://www.ultrapc.ma/"):
        # Attempt a best-effort relative-to-absolute guard; if the URL is
        # already absolute but wrong host, skip it.
        return None

    # Build a retailer_sku from id_product (integer -> string)
    retailer_sku = str(product_id)

    return {
        "title": name,
        "price_mad": price,
        "url": url,
        "retailer_sku": retailer_sku,
        "brand": manufacturer,
    }


def _parse_price_fallback(raw: str | None) -> Decimal | None:
    """Fallback price parser using regex if the structured field is absent.

    This is a secondary attempt and will only be used when the primary
    ``price_amount`` or ``price`` field is missing from the JSON payload.
    """
    if not isinstance(raw, str) or not raw.strip():
        return None

    # Look for the pattern: number (with optional space thousands / comma decimal) + MAD
    match = re.search(r"(\d[\d\s,]*(?:,\d{2})?)\s*MAD", raw, re.IGNORECASE)
    if not match:
        return None

    price_str = match.group(1).strip()
    price_str = price_str.replace(" ", "").replace(",", ".")
    try:
        return Decimal(price_str)
    except Exception:  # pragma: no cover - defensive
        return None


class UltraPCAdapter(RetailerAdapter):
    """Adapter for UltraPC (ultrapc.ma)."""

    slug = "ultrapc"

    async def search(
        self,
        criteria: SearchCriteria,
        *,
        limit: int,
    ) -> Sequence[SearchHit]:
        """Search UltraPC for the given criteria.

        Returns up to *limit* SearchHit objects, bounded to 5 pages of 32
        results each.  Uses AJAX headers to request JSON from the search
        endpoint.

        The adapter does not assume any category eligibility; the caller
        (e.g. RetailerDiscoveryService) decides whether UltraPC is permitted
        for the requested product category.
        """
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100")

        query = str(criteria.query) if criteria.query else ""
        if not query:
            return []

        hits: list[SearchHit] = []
        seen_urls: set[str] = set()
        seen_ids: set[str] = set()

        async with httpx.AsyncClient(
            headers={**JSON_HEADERS, "User-Agent": USER_AGENT},
            timeout=httpx.Timeout(10.0, connect=5.0),
        ) as client:
            for page in range(1, MAX_PAGES + 1):
                params = {"controller": "search", "s": query, "page": page}
                try:
                    res = await client.get(
                        SEARCH_URL,
                        params=params,
                    )
                except (httpx.TimeoutException, httpx.ConnectError):
                    # Transient network failure — stop searching.
                    break

                if res.status_code == 403:
                    # Access denied — stop and do not retry.
                    break
                if res.status_code == 429:
                    # Rate-limited — stop; do not retry aggressively.
                    break
                if res.status_code != 200:
                    # Any other non-200 response stop searching.
                    break

                content_type = res.headers.get("content-type", "")
                is_json = "application/json" in content_type

                if is_json:
                    try:
                        data = res.json()
                    except Exception:
                        break
                    products = data.get("products", [])
                    for prod in products:
                        extracted = _extract_from_json_product(prod)
                        if extracted is None:
                            continue
                        url = extracted["url"]
                        retailer_sku = extracted["retailer_sku"]

                        # Deduplicate by URL first, then by retailer_sku
                        if url in seen_urls or retailer_sku in seen_ids:
                            continue
                        seen_urls.add(url)
                        seen_ids.add(retailer_sku)

                        hit = SearchHit(
                            url=url,
                            retailer_sku=retailer_sku,
                        )
                        hits.append(hit)

                        if len(hits) >= limit:
                            return hits
                else:
                    # HTML fallback not needed for production; treat as end.
                    break

                # Be polite: approximately 1 second between pages.
                # We use a brief sleep that does not block the event loop
                # excessively in the async context.
                await asyncio.sleep(1.0)

        return hits

    async def fetch(self, hit: SearchHit) -> RetailerExtraction:
        """Fetch the detailed extraction for a single SearchHit.

        Returns a RetailerExtraction containing all extractable fields.
        Fields that cannot be extracted are left as FieldStatus.MISSING.
        """
        url = hit.url

        # Basic URL validation
        if not url.startswith("https://www.ultrapc.ma/"):
            from app.domain.ingestion.fields import FieldExtraction as _FE
            from datetime import datetime as _dt

            return RetailerExtraction(
                source_url=url,
                retailer_sku=hit.retailer_sku or "",
                title=_FE(status=FieldStatus.ABSENT, value=""),
                description=_FE(status=FieldStatus.ABSENT, value=""),
                brand=_FE(status=FieldStatus.ABSENT, value=""),
                gtin=_FE(status=FieldStatus.ABSENT, value=""),
                mpn=_FE(status=FieldStatus.ABSENT, value=""),
                model_attributes={},
                price=_FE(status=FieldStatus.ABSENT, value=Money(amount=Decimal("0"), currency="MAD")),
                currency=_FE(status=FieldStatus.ABSENT, value="MAD"),
                availability=_FE(status=FieldStatus.ABSENT, value=""),
                images=_FE(status=FieldStatus.ABSENT, value=()),
                observed_at=_dt.now(timezone.utc),
                raw_payload={},
            )

        async with httpx.AsyncClient(
            headers={**JSON_HEADERS, "User-Agent": USER_AGENT},
            timeout=httpx.Timeout(10.0, connect=5.0),
        ) as client:
            try:
                res = await client.get(url, follow_redirects=True)
            except (httpx.TimeoutException, httpx.ConnectError):
                from datetime import datetime as _dt

                return RetailerExtraction(
                    source_url=url,
                    retailer_sku=hit.retailer_sku or "",
                    title=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    description=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    brand=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    gtin=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    mpn=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    model_attributes={},
                    price=FieldExtraction(status=FieldStatus.ABSENT, value=Money(amount=Decimal("0"), currency="MAD")),
                    currency=FieldExtraction(status=FieldStatus.ABSENT, value="MAD"),
                    availability=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    images=FieldExtraction(status=FieldStatus.ABSENT, value=()),
                    observed_at=datetime.now(timezone.utc),
                    raw_payload={},
                )

            if res.status_code != 200:
                from datetime import datetime as _dt

                return RetailerExtraction(
                    source_url=url,
                    retailer_sku=hit.retailer_sku or "",
                    title=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    description=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    brand=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    gtin=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    mpn=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    model_attributes={},
                    price=FieldExtraction(status=FieldStatus.ABSENT, value=Money(amount=Decimal("0"), currency="MAD")),
                    currency=FieldExtraction(status=FieldStatus.ABSENT, value="MAD"),
                    availability=FieldExtraction(status=FieldStatus.ABSENT, value=""),
                    images=FieldExtraction(status=FieldStatus.ABSENT, value=()),
                    observed_at=datetime.now(timezone.utc),
                    raw_payload={},
                )

            html = res.text

        # Attempt to extract JSON-LD product schema; fall back to HTML parsing.
        # Since the search API already gave us the basic data, the detail page
        # primarily confirms/ enriches what we have.  We still mark fields as
        # MISSING when they cannot be confirmed.

        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")

        # Try JSON-LD extraction first
        title = FieldExtraction(status=FieldStatus.MISSING, value="")
        brand = FieldExtraction(status=FieldStatus.MISSING, value="")
        availability = FieldExtraction(status=FieldStatus.MISSING, value="")

        # Look for JSON-LD
        ld_script = soup.find("script", type="application/ld+json")
        if ld_script and ld_script.string:
            import json

            try:
                ld = json.loads(ld_script.string)
                # Handle both single object and array
                if isinstance(ld, list):
                    ld = ld[0]
                if isinstance(ld, dict):
                    # Product schema fields
                    title_val = ld.get("name")
                    brand_val = ld.get("brand")
                    if isinstance(title_val, str) and title_val.strip():
                        title = FieldExtraction(status=FieldStatus.PRESENT, value=title_val.strip())
                    if isinstance(brand_val, str) and brand_val.strip():
                        brand = FieldExtraction(status=FieldStatus.PRESENT, value=brand_val.strip())
                    # availability
                    avail_val = ld.get("availability")
                    if avail_val is not None:
                        # Normalize to a simple string
                        if isinstance(avail_val, str):
                            availability = FieldExtraction(status=FieldStatus.PRESENT, value=avail_val.strip())
                        elif isinstance(avail_val, dict):
                            # Take the last part of the URL as a signal
                            last = avail_val.get("@id", avail_val.get("name", ""))
                            if isinstance(last, str) and last.strip():
                                availability = FieldExtraction(status=FieldStatus.PRESENT, value=last.strip())
                        else:
                            availability = FieldExtraction(status=FieldStatus.PRESENT, value=str(avail_val).strip())
            except Exception:
                pass  # JSON-LD present but malformed — keep fields MISSING

        # HTML fallback for title/brand if JSON-LD was absent or empty
        if title.status is FieldStatus.MISSING:
            # Look for the product title in the HTML
            h1 = soup.select_one("h1.product-name, h1.product_title, .product-main h1")
            if h1 and h1.get_text(strip=True):
                title = FieldExtraction(status=FieldStatus.PRESENT, value=h1.get_text(strip=True))

        if brand.status is FieldStatus.MISSING:
            # Try meta tag or Open Graph
            meta_brand = soup.find("meta", attrs={"property": "og:brand"})
            if meta_brand and meta_brand.get("content"):
                brand = FieldExtraction(status=FieldStatus.PRESENT, value=meta_brand["content"].strip())

        # Parse price from the detail page if available
        price_val: Decimal | None = None
        price_str_from_html = ""

        # Look for price in JSON-LD first
        if title.status is not FieldStatus.MISSING or True:
            ld_script2 = soup.find("script", type="application/ld+json")
            if ld_script2 and ld_script2.string:
                import json

                try:
                    ld2 = json.loads(ld_script2.string)
                    if isinstance(ld2, list):
                        ld2 = ld2[0]
                    if isinstance(ld2, dict):
                        # Check multiple possible price keys
                        for key in ["price", "priceAmount", " sellingPrice", "offer.price"]:
                            if key in ld2:
                                price_raw = ld2[key]
                                if isinstance(price_raw, str):
                                    price_val = _parse_price_mad(price_raw)
                                elif isinstance(price_raw, (int, float, Decimal)):
                                    price_val = Decimal(str(price_raw))
                                break
                        # Also check offer structured bundle
                        if price_val is None and "offer" in ld2:
                            offer = ld2["offer"]
                            if isinstance(offer, dict):
                                for key in ["price", "priceAmount"]:
                                    if key in offer:
                                        price_raw = offer[key]
                                        if isinstance(price_raw, str):
                                            price_val = _parse_price_mad(price_raw)
                                        elif isinstance(price_raw, (int, float, Decimal)):
                                            price_val = Decimal(str(price_raw))
                                # Also check price_currency
                                if price_val is None and "priceCurrency" in offer:
                                    # already validated elsewhere
                                        pass
                except Exception:
                    pass

        # HTML price fallback
        if price_val is None:
            # Look for price elements
            price_elem = soup.select_one(".price, .product-price, .price-final")
            if price_elem:
                price_text = price_elem.get_text(" ", strip=True)
                price_val = _parse_price_mad(price_text)

        # Build currency field
        currency_val: str | None = None
        if price_val is not None:
            currency_val = "MAD"
        else:
            # Try to extract from JSON-LD priceCurrency or meta
            currency_meta = soup.find("meta", attrs={"property": "og:price:currency"})
            if currency_meta and currency_meta.get("content"):
                currency_val = currency_meta["content"].strip()[:3].upper()
                if len(currency_val) != 3:
                    currency_val = None
            if currency_val is None:
                currency_val = "MAD"  # default assumption for UltraPC

        # Parse availability if not already found
        if availability.status is FieldStatus.MISSING:
            # Look for stock status indicators
            stock_indicators = soup.select(".stock, .availability, .out-of-stock, .in-stock")
            for ind in stock_indicators:
                ind_text = ind.get_text(" ", strip=True).lower()
                if any(kw in ind_text for kw in ["en stock", "available", "in stock"]):
                    availability = FieldExtraction(status=FieldStatus.PRESENT, value="in stock")
                    break
            if availability.status is FieldStatus.MISSING:
                # Default: unknown; we do not infer stock from absence of out-of-stock text
                availability = FieldExtraction(status=FieldStatus.MISSING, value="")

        # Build images tuple with validation and prioritization
        images: tuple[str, ...] = ()
        img_tags = soup.select('img[src], picture img')
        valid_images: list[str] = []
        for img in img_tags[:10]:
            src = img.get("src") or img.get("data-src") or ""
            if not src or not src.startswith("http"):
                continue
            try:
                from urllib.parse import urlparse
                parsed = urlparse(src)
                if parsed.scheme not in {"http", "https"}:
                    continue
                if "ultrapc.ma" not in parsed.netloc:
                    continue
            except Exception:
                continue
            valid_images.append(src)
        images = tuple(valid_images[:3])

        # Finalize RetailerExtraction
        from datetime import datetime as _dt

        return RetailerExtraction(
            source_url=url,
            retailer_sku=hit.retailer_sku or "",
            title=title,
            description=FieldExtraction(status=FieldStatus.MISSING, value=""),
            brand=brand,
            gtin=FieldExtraction(status=FieldStatus.MISSING, value=""),
            mpn=FieldExtraction(status=FieldStatus.MISSING, value=""),
            model_attributes={},
            price=FieldExtraction(
                status=FieldStatus.PRESENT if price_val is not None else FieldStatus.MISSING,
                value=Money(amount=price_val or Decimal("0"), currency=currency_val or "MAD"),
            ),
            currency=FieldExtraction(
                status=FieldStatus.PRESENT if currency_val else FieldStatus.MISSING,
                value=currency_val or "MAD",
            ),
            availability=availability,
            images=FieldExtraction(status=FieldStatus.PRESENT if images else FieldStatus.MISSING, value=images),
            observed_at=_dt.now(timezone.utc),
            raw_payload={"search_url": SEARCH_URL, "detail_url": url, "hit_url": hit.url},
        )