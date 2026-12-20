"""Repository for idempotent retailer observations.

Repositories never commit: the caller owns the ``AsyncSession`` transaction.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.ingestion.urls import url_identity_key
from app.models import RetailerObservation

__all__ = [
    "MAX_RAW_PAYLOAD_BYTES",
    "PayloadTooLargeError",
    "RetailerObservationRepository",
    "UnsafePayloadError",
]

MAX_RAW_PAYLOAD_BYTES = 2_000_000

_SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "cookies",
        "set-cookie",
        "token",
        "access_token",
        "refresh_token",
        "password",
        "secret",
        "api_key",
        "headers",
    }
)
_ALLOWED_STATUSES = frozenset({"success", "partial", "failed", "oversized"})


class PayloadTooLargeError(ValueError):
    """Raised with deterministic identity for an oversized raw payload.

    The payload itself is never persisted. Callers may record an explicit
    metadata-only observation using ``content_hash`` and ``payload_size_bytes``.
    """

    def __init__(
        self,
        *,
        content_hash: str,
        payload_size_bytes: int,
        limit_bytes: int,
    ):
        self.content_hash = content_hash
        self.payload_size_bytes = payload_size_bytes
        self.limit_bytes = limit_bytes
        super().__init__(
            f"raw payload is {payload_size_bytes} bytes "
            f"(hash {content_hash}), limit is {limit_bytes}"
        )


class UnsafePayloadError(ValueError):
    """Raised when a raw payload contains credentials or headers."""


def _reject_sensitive(value: object, path: str = "raw_payload") -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if isinstance(key, str) and key.casefold() in _SENSITIVE_KEYS:
                raise UnsafePayloadError(f"sensitive key at {path}.{key}")
            _reject_sensitive(item, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _reject_sensitive(item, f"{path}[{index}]")


def _json_compatible(value: object) -> object:
    """Thaw read-only mappings/tuples into JSON-compatible containers."""
    if isinstance(value, Mapping):
        return {key: _json_compatible(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_compatible(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"unsupported raw payload value: {type(value).__name__}")


def _canonical_payload(payload: object) -> tuple[str, object]:
    compatible = _json_compatible(payload)
    try:
        serialized = json.dumps(
            compatible,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
    except (TypeError, ValueError) as exc:
        raise TypeError("raw payload must be JSON-compatible") from exc
    return serialized, compatible


class RetailerObservationRepository:
    """Persistence for distinct fetched retailer content."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def record(
        self,
        retailer_id: UUID,
        *,
        source_kind: str,
        source_url: str,
        observed_at: datetime,
        status: str,
        raw_payload: object | None,
        retailer_external_id: str | None = None,
        content_hash: str | None = None,
        payload_size_bytes: int | None = None,
        raw_payload_expires_at: datetime | None = None,
        extraction_error: str | None = None,
    ) -> RetailerObservation:
        """Insert or return the observation for this retailer and content.

        Identical content resolves to one row and only ``last_seen_at`` moves.
        Oversized payloads are rejected loudly; callers may record an explicit
        ``oversized`` row with a hash and size but no payload.
        """
        if not isinstance(retailer_id, UUID):
            raise TypeError("retailer_id must be a UUID")
        if not isinstance(observed_at, datetime) or observed_at.tzinfo is None:
            raise ValueError("observed_at must be timezone-aware")
        if status not in _ALLOWED_STATUSES:
            raise ValueError(f"unknown observation status: {status!r}")
        if not isinstance(source_kind, str) or not source_kind.strip():
            raise ValueError("source_kind must be non-empty")

        key = url_identity_key(source_url)
        stored_payload: object | None = None

        if raw_payload is not None:
            _reject_sensitive(raw_payload)
            serialized, stored_payload = _canonical_payload(raw_payload)
            encoded = serialized.encode("utf-8")
            size = len(encoded)
            computed_hash = hashlib.sha256(encoded).hexdigest()
            if size > MAX_RAW_PAYLOAD_BYTES:
                raise PayloadTooLargeError(
                    content_hash=computed_hash,
                    payload_size_bytes=size,
                    limit_bytes=MAX_RAW_PAYLOAD_BYTES,
                )
            if content_hash is not None and content_hash != computed_hash:
                raise ValueError("content_hash does not match the raw payload")
            content_hash = computed_hash
            if payload_size_bytes is not None and payload_size_bytes != size:
                raise ValueError("payload_size_bytes does not match the payload")
            payload_size_bytes = size
            if status == "oversized":
                raise ValueError("oversized observations must not carry a payload")
        else:
            if status != "oversized" and extraction_error is None:
                raise ValueError("a payload-less observation needs a reason")
            if content_hash is None or len(content_hash) != 64:
                raise ValueError("payload-less observations require a content hash")
            if payload_size_bytes is None or payload_size_bytes < 0:
                raise ValueError("payload-less observations require a payload size")

        statement = pg_insert(RetailerObservation).values(
            retailer_id=retailer_id,
            source_kind=source_kind,
            source_url=source_url,
            url_key=key,
            retailer_external_id=retailer_external_id,
            observed_at=observed_at,
            status=status,
            content_hash=content_hash,
            raw_payload=stored_payload,
            payload_size_bytes=payload_size_bytes,
            raw_payload_expires_at=raw_payload_expires_at,
            extraction_error=extraction_error,
        )
        statement = statement.on_conflict_do_update(
            index_elements=[
                RetailerObservation.retailer_id,
                RetailerObservation.content_hash,
            ],
            set_={"last_seen_at": func.now()},
        )
        await self.session.execute(statement)
        await self.session.flush()

        observation = await self.get(retailer_id, content_hash)
        if observation is None:
            raise RuntimeError("observation upsert did not produce a row")
        return observation

    async def get(
        self, retailer_id: UUID, content_hash: str
    ) -> RetailerObservation | None:
        return await self.session.scalar(
            select(RetailerObservation).where(
                RetailerObservation.retailer_id == retailer_id,
                RetailerObservation.content_hash == content_hash,
            )
        )
