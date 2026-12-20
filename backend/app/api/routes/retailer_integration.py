"""API routes for retailer search and ingestion."""

from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.api.dependencies import (
    AdapterRegistryDep,
    CacheDep,
    CuratorUser,
    CurrentUser,
    SessionFactoryDep,
)
from app.domain.ingestion.search import SearchCriteria, SearchHit
from app.domain.normalization.text import NormalizedText
from app.integrations.retailer import UnsupportedRetailerError
from app.schemas.retailer_integration import (
    IngestionItemRead,
    IngestionSummaryRead,
    RetailerIngestRequest,
    RetailerIngestResponse,
    RetailerSearchRequest,
    RetailerSearchResponse,
    SearchHitRead,
)
from app.services.registries import (
    UnsupportedCategoryError,
    resolve_attribute_registry,
)
from app.services.retailer_integration import (
    RetailerAdapterNotConfiguredError,
    RetailerIngestionBatchResult,
    RetailerIntegrationService,
    RetailerNotFoundError,
    RetailerSearchError,
)

router = APIRouter()


def _adapter_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


def _not_found(exc: Exception) -> HTTPException:
    return HTTPException(status_code=404, detail="Retailer not found")


@router.post(
    "/{retailer_id}/search",
    response_model=RetailerSearchResponse,
    responses={
        401: {"description": "Not authenticated"},
        404: {"description": "Retailer not found"},
        422: {"description": "Unsupported adapter or category"},
        502: {"description": "Retailer search failed"},
    },
)
async def search_retailer(
    retailer_id: UUID,
    payload: RetailerSearchRequest,
    current_user: CurrentUser,
    session_factory: SessionFactoryDep,
    registry: AdapterRegistryDep,
):
    """Search one retailer through its configured adapter (read-only)."""
    service = RetailerIntegrationService(session_factory, registry)
    criteria = SearchCriteria(
        query=NormalizedText(payload.query),
        category=payload.category,
        brand=payload.brand,
    )

    try:
        hits = await service.search(retailer_id, criteria, limit=payload.limit)
    except RetailerNotFoundError as exc:
        raise _not_found(exc) from exc
    except (RetailerAdapterNotConfiguredError, UnsupportedRetailerError) as exc:
        raise _adapter_error(exc) from exc
    except RetailerSearchError as exc:
        raise HTTPException(status_code=502, detail="Retailer search failed") from exc

    return RetailerSearchResponse(
        hits=[SearchHitRead(url=hit.url, retailer_sku=hit.retailer_sku) for hit in hits]
    )


def _item_to_read(item) -> IngestionItemRead:
    result = item.result
    return IngestionItemRead(
        url=item.url,
        status=item.status,
        listing_id=result.listing_id if result is not None else None,
        product_id=result.product_id if result is not None else None,
        decision=result.decision if result is not None else None,
        normalized=result.normalized if result is not None else None,
        matched=result.matched if result is not None else None,
        error=item.error,
    )


def _to_response(batch: RetailerIngestionBatchResult) -> RetailerIngestResponse:
    statuses = [item.status for item in batch.items]
    return RetailerIngestResponse(
        retailer_id=batch.retailer_id,
        adapter_slug=batch.adapter_slug,
        items=[_item_to_read(item) for item in batch.items],
        summary=IngestionSummaryRead(
            total=len(statuses),
            succeeded=statuses.count("succeeded"),
            failed=statuses.count("failed"),
            in_progress=statuses.count("in_progress"),
        ),
    )


@router.post(
    "/{retailer_id}/ingest",
    response_model=RetailerIngestResponse,
    responses={
        401: {"description": "Not authenticated"},
        403: {"description": "Curator or admin required"},
        404: {"description": "Retailer not found"},
        422: {"description": "Invalid request, category or adapter"},
    },
)
async def ingest_retailer_hits(
    retailer_id: UUID,
    payload: RetailerIngestRequest,
    current_user: CuratorUser,
    session_factory: SessionFactoryDep,
    registry: AdapterRegistryDep,
    cache: CacheDep,
):
    """Fetch selected hits and ingest them; curator or admin only."""
    service = RetailerIntegrationService(session_factory, registry, cache)
    hits = tuple(
        SearchHit(url=item.url, retailer_sku=item.retailer_sku) for item in payload.hits
    )

    try:
        resolve_attribute_registry(payload.category)
        batch = await service.ingest_hits(
            retailer_id,
            hits,
            category=payload.category,
        )
    except UnsupportedCategoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RetailerNotFoundError as exc:
        raise _not_found(exc) from exc
    except (RetailerAdapterNotConfiguredError, UnsupportedRetailerError) as exc:
        raise _adapter_error(exc) from exc

    return _to_response(batch)
