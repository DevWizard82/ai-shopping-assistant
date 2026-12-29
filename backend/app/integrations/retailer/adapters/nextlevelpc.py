"""NextLevelPC retailer adapter.

Searches https://www.nextlevelpc.ma/recherche?controller=search&s=<query>&page=<n>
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
from app.domain.normalization.hardware import HARDWARE_CATEGORIES
from app.integrations.retailer.base import RetailerAdapter

__all__ = ["NextLevelPCAdapter"]

SEARCH_URL = "https://www.nextlevelpc.ma/recherche"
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
    if not (url.startswith("https://nextlevelpc.ma/") or url.startswith("https://www.nextlevelpc.ma/")):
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
    price_str = re.sub(r"[\s\u00a0\u202f]+", "", price_str).replace(",", ".")
    try:
        return Decimal(price_str)
    except Exception:  # pragma: no cover - defensive
        return None


class NextLevelPCAdapter(RetailerAdapter):
    """Adapter for NextLevelPC (nextlevelpc.ma)."""

    slug = "nextlevelpc"
    supported_categories = frozenset(
        category
        for category in HARDWARE_CATEGORIES
        if category.startswith("electronics.")
    )

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def _get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        accept_html: bool = False,
    ) -> httpx.Response:
        if self._client is not None:
            return await self._client.get(url, params=params)
        headers = (
            {
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            }
            if accept_html
            else {**JSON_HEADERS, "User-Agent": USER_AGENT}
        )
        async with httpx.AsyncClient(
            headers=headers,
            timeout=httpx.Timeout(10.0, connect=5.0),
        ) as client:
            return await client.get(url, params=params, follow_redirects=True)

    async def search(
        self,
        criteria: SearchCriteria,
        *,
        limit: int,
    ) -> Sequence[SearchHit]:
        """Search NextLevelPC for the given criteria.

        Returns up to *limit* SearchHit objects, bounded to 5 pages of 32
        results each.  Uses AJAX headers to request JSON from the search
        endpoint.

        The adapter does not assume any category eligibility; the caller
        (e.g. RetailerDiscoveryService) decides whether NextLevelPC is permitted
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

        for page in range(1, MAX_PAGES + 1):
            params = {"controller": "search", "s": query, "page": page}
            try:
                res = await self._get(SEARCH_URL, params=params)
            except (httpx.TimeoutException, httpx.ConnectError):
                # Transient network failure — stop searching.
                break

            if res.status_code in (403, 429) or res.status_code != 200:
                break

            content_type = res.headers.get("content-type", "")
            if "application/json" not in content_type:
                break

            try:
                data = res.json()
            except Exception:
                break

            products = data.get("products", [])
            if not products:
                break

            added_on_page = 0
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
                added_on_page += 1

                hits.append(SearchHit(url=url, retailer_sku=retailer_sku))
                if len(hits) >= limit:
                    return hits

            if added_on_page == 0:
                break

            if self._client is None:
                await asyncio.sleep(1.0)

        return hits

    @staticmethod
    def _empty_extraction(url: str, retailer_sku: str | None) -> RetailerExtraction:
        return RetailerExtraction(
            source_url=url,
            retailer_sku=retailer_sku,
            title=FieldExtraction.missing(),
            description=FieldExtraction.missing(),
            brand=FieldExtraction.missing(),
            gtin=FieldExtraction.missing(),
            mpn=FieldExtraction.missing(),
            model_attributes={},
            price=FieldExtraction.missing(),
            currency=FieldExtraction.missing(),
            availability=FieldExtraction.missing(),
            images=FieldExtraction.missing(),
            observed_at=datetime.now(timezone.utc),
            raw_payload={},
        )

    async def fetch(self, hit: SearchHit) -> RetailerExtraction:
        """Fetch the detailed extraction for a single SearchHit.

        Returns a RetailerExtraction containing all extractable fields.
        Fields that cannot be extracted are left as FieldStatus.MISSING.
        """
        url = hit.url

        if not (url.startswith("https://nextlevelpc.ma/") or url.startswith("https://www.nextlevelpc.ma/")):
            return self._empty_extraction(url, hit.retailer_sku)

        try:
            res = await self._get(url, accept_html=True)
        except (httpx.TimeoutException, httpx.ConnectError):
            return self._empty_extraction(url, hit.retailer_sku)

        if res.status_code != 200:
            return self._empty_extraction(url, hit.retailer_sku)

        html = res.text

        # Attempt to extract JSON-LD product schema; fall back to HTML parsing.
        # Since the search API already gave us the basic data, the detail page
        # primarily confirms/ enriches what we have.  We still mark fields as
        # MISSING when they cannot be confirmed.

        from bs4 import BeautifulSoup
        import json as _json

        soup = BeautifulSoup(html, "html.parser")

        title = FieldExtraction.missing()
        brand = FieldExtraction.missing()
        availability = FieldExtraction.missing()
        price_val: Decimal | None = None
        currency_val: str | None = None

        # Look for JSON-LD Product schema
        ld_images: list[str] = []
        for ld_script in soup.find_all("script", type="application/ld+json"):
            if not ld_script.string:
                continue
            try:
                ld = _json.loads(ld_script.string)
                if isinstance(ld, list):
                    ld = next(
                        (
                            item
                            for item in ld
                            if isinstance(item, dict)
                            and str(item.get("@type", "")).lower() == "product"
                        ),
                        next((item for item in ld if isinstance(item, dict)), {}),
                    )
                if not isinstance(ld, dict):
                    continue
                ld_type = str(ld.get("@type", "")).lower()
                if ld_type and ld_type != "product":
                    continue

                title_val = ld.get("name")
                if isinstance(title_val, str) and title_val.strip():
                    title = FieldExtraction.present(title_val.strip())

                brand_val = ld.get("brand")
                if isinstance(brand_val, str) and brand_val.strip():
                    brand = FieldExtraction.present(brand_val.strip())
                elif isinstance(brand_val, dict):
                    bname = brand_val.get("name")
                    if isinstance(bname, str) and bname.strip():
                        brand = FieldExtraction.present(bname.strip())

                img_val = ld.get("image")
                if isinstance(img_val, str) and img_val.startswith("http"):
                    ld_images.append(img_val)
                elif isinstance(img_val, list):
                    for iv in img_val:
                        if isinstance(iv, str) and iv.startswith("http"):
                            ld_images.append(iv)

                offers = ld.get("offers") or ld.get("offer")
                if isinstance(offers, list):
                    offers = next((o for o in offers if isinstance(o, dict)), None)

                # Availability from top-level or offers
                avail_val = ld.get("availability")
                if avail_val is None and isinstance(offers, dict):
                    avail_val = offers.get("availability")
                if avail_val is not None:
                    if isinstance(avail_val, str) and avail_val.strip():
                        availability = FieldExtraction.present(avail_val.strip())
                    elif isinstance(avail_val, dict):
                        last = avail_val.get("@id", avail_val.get("name", ""))
                        if isinstance(last, str) and last.strip():
                            availability = FieldExtraction.present(last.strip())

                # Price & currency from top-level or offers
                for source in (offers if isinstance(offers, dict) else {}, ld):
                    if price_val is None:
                        for key in ("price", "priceAmount", "sellingPrice"):
                            if key in source and source[key] is not None:
                                price_raw = source[key]
                                if isinstance(price_raw, str):
                                    price_val = _parse_price_mad(price_raw)
                                    if price_val is None:
                                        try:
                                            price_val = Decimal(price_raw.strip())
                                        except Exception:
                                            price_val = None
                                elif isinstance(price_raw, (int, float, Decimal)):
                                    price_val = Decimal(str(price_raw))
                                if price_val is not None:
                                    break
                    if currency_val is None and isinstance(source.get("priceCurrency"), str):
                        curr = source["priceCurrency"].strip().upper()
                        if len(curr) == 3:
                            currency_val = curr
            except Exception:
                continue

        # HTML fallback for title/brand if JSON-LD was absent or empty
        if title.status is FieldStatus.MISSING:
            h1 = soup.select_one("h1.product-name, h1.product_title, .product-main h1, h1")
            if h1 and h1.get_text(strip=True):
                title = FieldExtraction.present(h1.get_text(strip=True))

        if brand.status is FieldStatus.MISSING:
            meta_brand = soup.find("meta", attrs={"property": "og:brand"})
            if meta_brand and meta_brand.get("content"):
                brand = FieldExtraction.present(meta_brand["content"].strip())

        # HTML price fallback
        if price_val is None:
            price_meta = soup.find("meta", attrs={"property": "product:price:amount"})
            if price_meta and price_meta.get("content"):
                try:
                    price_val = Decimal(price_meta["content"].strip())
                except Exception:
                    price_val = None

        if price_val is None:
            price_elem = soup.select_one(
                ".current-price [itemprop='price'], .current-price .price, .product-price, .price-final, .price"
            )
            if price_elem:
                content_attr = price_elem.get("content")
                if isinstance(content_attr, str) and content_attr.strip():
                    try:
                        price_val = Decimal(content_attr.strip())
                    except Exception:
                        price_val = None
                if price_val is None:
                    price_val = _parse_price_mad(price_elem.get_text(" ", strip=True))

        if currency_val is None:
            currency_meta = soup.find("meta", attrs={"property": "og:price:currency"})
            if currency_meta and currency_meta.get("content"):
                curr = currency_meta["content"].strip()[:3].upper()
                if len(curr) == 3:
                    currency_val = curr
        if currency_val is None and price_val is not None:
            currency_val = "MAD"

        # Parse availability if not already found
        if availability.status is FieldStatus.MISSING:
            stock_indicators = soup.select(".stock, .availability, .out-of-stock, .in-stock")
            for ind in stock_indicators:
                ind_text = ind.get_text(" ", strip=True).lower()
                if any(kw in ind_text for kw in ["en stock", "available", "in stock"]):
                    availability = FieldExtraction.present("in stock")
                    break

        # Build images tuple with validation and prioritization
        og_image = soup.find("meta", attrs={"property": "og:image"})
        og_url = (
            og_image.get("content", "").strip()
            if og_image and isinstance(og_image.get("content"), str)
            else ""
        )
        candidate_urls: list[str] = list(ld_images)
        if og_url:
            candidate_urls.append(og_url)
        for img in soup.select(".product-cover img, .images-container img, img[src], picture img")[:15]:
            src = img.get("src") or img.get("data-src") or ""
            if isinstance(src, str) and src:
                candidate_urls.append(src)

        valid_images: list[str] = []
        for src in candidate_urls:
            if not src or not src.startswith("http"):
                continue
            low_src = src.lower()
            if any(skip in low_src for skip in ("logo", "stores_default", ".svg", "icon")):
                continue
            try:
                from urllib.parse import urlparse
                parsed = urlparse(src)
                if parsed.scheme not in {"http", "https"}:
                    continue
                if "nextlevelpc.ma" not in parsed.netloc:
                    continue
            except Exception:
                continue
            if src not in valid_images:
                valid_images.append(src)
        images = tuple(valid_images[:3])

        return RetailerExtraction(
            source_url=url,
            retailer_sku=hit.retailer_sku,
            title=title,
            description=FieldExtraction.missing(),
            brand=brand,
            gtin=FieldExtraction.missing(),
            mpn=FieldExtraction.missing(),
            model_attributes={},
            price=(
                FieldExtraction.present(
                    Money(amount=price_val, currency=currency_val or "MAD")
                )
                if price_val is not None
                else FieldExtraction.missing()
            ),
            currency=(
                FieldExtraction.present(currency_val)
                if currency_val is not None
                else FieldExtraction.missing()
            ),
            availability=availability,
            images=(
                FieldExtraction.present(images)
                if images
                else FieldExtraction.missing()
            ),
            observed_at=datetime.now(timezone.utc),
            raw_payload={"search_url": SEARCH_URL, "detail_url": url, "hit_url": hit.url},
        )