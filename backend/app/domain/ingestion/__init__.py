"""Pure retailer-ingestion domain contracts."""

from app.domain.ingestion.extraction import RetailerExtraction
from app.domain.ingestion.fields import FieldExtraction, FieldStatus
from app.domain.ingestion.fingerprint import (
    FINGERPRINT_FIELDS,
    content_fingerprint,
    extraction_content_document,
)
from app.domain.ingestion.search import (
    MAX_SEARCH_LIMIT,
    SearchCriteria,
    SearchHit,
    validate_search_limit,
)
from app.domain.ingestion.urls import (
    TRACKING_PARAMETERS,
    canonicalize_url,
    url_identity_key,
)

__all__ = [
    "FINGERPRINT_FIELDS",
    "MAX_SEARCH_LIMIT",
    "TRACKING_PARAMETERS",
    "FieldExtraction",
    "FieldStatus",
    "RetailerExtraction",
    "SearchCriteria",
    "SearchHit",
    "canonicalize_url",
    "content_fingerprint",
    "extraction_content_document",
    "url_identity_key",
    "validate_search_limit",
]
