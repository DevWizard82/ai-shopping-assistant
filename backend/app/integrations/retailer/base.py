"""Retailer adapter protocol.

Adapters perform I/O and source-specific parsing only. They never access the
database, normalize, match, persist listings or associate products.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.search import SearchCriteria, SearchHit

__all__ = ["RetailerAdapter"]


@runtime_checkable
class RetailerAdapter(Protocol):
    """Minimal structural contract every retailer adapter satisfies."""

    slug: str

    async def search(
        self,
        criteria: SearchCriteria,
        *,
        limit: int,
    ) -> Sequence[SearchHit]: ...

    async def fetch(self, hit: SearchHit) -> RetailerExtraction: ...
