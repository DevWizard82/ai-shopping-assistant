"""Request/response schemas for retailer integration endpoints."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.domain.ingestion.urls import canonicalize_url


class SearchHitRead(BaseModel):
    url: str
    retailer_sku: str | None = None

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        canonicalize_url(value)
        return value

    @field_validator("retailer_sku")
    @classmethod
    def _validate_sku(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("retailer_sku must be non-empty or null")
        return value


class RetailerSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    category: str | None = Field(default=None, max_length=150)
    brand: str | None = Field(default=None, max_length=150)
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator("query")
    @classmethod
    def _validate_query(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("query must not be blank")
        return value.strip()

    @field_validator("category", "brand")
    @classmethod
    def _validate_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            raise ValueError("value must not be blank")
        return value.strip()


class RetailerSearchResponse(BaseModel):
    hits: list[SearchHitRead]


class RetailerIngestRequest(BaseModel):
    hits: list[SearchHitRead] = Field(min_length=1, max_length=10)
    category: str = Field(min_length=1, max_length=150)

    @field_validator("category")
    @classmethod
    def _validate_category(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("category must not be blank")
        return value.strip()


class IngestionItemRead(BaseModel):
    url: str
    status: Literal["succeeded", "in_progress", "failed"]
    listing_id: UUID | None = None
    product_id: UUID | None = None
    decision: str | None = None
    normalized: bool | None = None
    matched: bool | None = None
    error: str | None = None


class IngestionSummaryRead(BaseModel):
    total: int
    succeeded: int
    failed: int
    in_progress: int


class RetailerIngestResponse(BaseModel):
    retailer_id: UUID
    adapter_slug: str
    items: list[IngestionItemRead]
    summary: IngestionSummaryRead
