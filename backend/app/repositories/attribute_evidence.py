"""Repository for append-only attribute evidence and domain reconstruction.

Repositories never commit: the caller owns the ``AsyncSession`` transaction.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.normalization.attribute_codec import (
    CODEC_VERSION,
    canonical_json,
    decode_scalars,
    encode_attribute_value,
    encode_invalid_attribute_value,
)
from app.domain.normalization.attribute_set import AttributeEntry, AttributeSet
from app.domain.normalization.attribute_values import (
    AttributeKey,
    AttributeObservation,
    AttributeValue,
    InvalidAttributeValue,
)
from app.domain.normalization.attributes import AttributeRegistry
from app.domain.normalization.values import (
    Evidence,
    Provenanced,
    SourceKind,
    SourceRef,
    ValueState,
)
from app.models import Product, ProductAttributeEvidence

__all__ = [
    "AttributeEvidenceRepository",
    "attribute_evidence_hash",
]


def attribute_evidence_hash(
    *,
    attribute_key: str,
    payload_kind: str,
    state: str,
    source: SourceRef,
    payload: dict,
    codec_version: str = CODEC_VERSION,
) -> str:
    """SHA-256 of the canonical evidence identity.

    Excludes normalization version, generation and timestamps.
    """
    document = {
        "attribute_key": attribute_key,
        "payload_kind": payload_kind,
        "state": state,
        "source": {
            "kind": source.kind.value,
            "field": source.field,
            "listing_id": str(source.listing_id) if source.listing_id else None,
            "span": list(source.text_span) if source.text_span else None,
        },
        "payload": payload,
        "codec_version": codec_version,
    }
    return hashlib.sha256(canonical_json(document).encode("utf-8")).hexdigest()


def _row_to_evidence(row: ProductAttributeEvidence) -> Evidence[AttributeObservation]:
    key = AttributeKey(row.attribute_key)

    if row.payload_kind == "valid":
        payload: AttributeObservation = AttributeValue(
            key,
            decode_scalars(row.canonical_values, codec_version=row.codec_version),
            raw_text=tuple(row.raw_text),
            is_complete=row.is_complete,
        )
    else:
        payload = InvalidAttributeValue(key, row.raw_text, row.invalid_reason)

    source = SourceRef(
        kind=SourceKind(row.source_kind),
        field=row.source_field,
        listing_id=row.listing_id,
        text_span=(
            (row.text_span_start, row.text_span_end)
            if row.text_span_start is not None
            else None
        ),
    )

    return Evidence(value=payload, state=ValueState(row.state), source=source)


def _group_by_key(evidence):
    grouped: dict[AttributeKey, list[Evidence[AttributeObservation]]] = {}
    for item in evidence:
        payload = item.value
        grouped.setdefault(payload.key, []).append(item)
    return grouped.items()


class AttributeEvidenceRepository:
    """Persistence for attribute observations and their reconstruction.

    All methods use the caller's session and never commit.
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def record(
        self,
        product_id: UUID,
        evidence_record: Evidence[AttributeObservation],
        *,
        generation: int | None,
        normalization_version: str,
    ) -> None:
        """Insert evidence idempotently.

        Manual evidence requires ``generation=None`` and is never version-
        scoped. Non-manual evidence requires a generation and updates
        ``last_generation`` only forward.
        """
        if not isinstance(evidence_record, Evidence):
            raise TypeError("evidence_record must be Evidence")
        if not isinstance(generation, int) and generation is not None:
            raise TypeError("generation must be an int or None")

        state = evidence_record.state
        if state is ValueState.MANUAL:
            if generation is not None:
                raise ValueError("manual evidence must not carry a generation")
        elif generation is None:
            raise ValueError("normalization evidence requires a generation")

        payload = evidence_record.value
        if payload is None:
            raise ValueError("evidence payload must not be None")

        if isinstance(payload, InvalidAttributeValue):
            if state not in {ValueState.UNKNOWN, ValueState.AMBIGUOUS}:
                raise ValueError(
                    "InvalidAttributeValue evidence must be UNKNOWN or AMBIGUOUS"
                )
            payload_kind = "invalid"
            encoded = encode_invalid_attribute_value(payload)
            raw_text = payload.raw_text
        else:
            payload_kind = "valid"
            encoded = encode_attribute_value(payload)
            raw_text = list(payload.raw_text)

        digest = attribute_evidence_hash(
            attribute_key=payload.key.value,
            payload_kind=payload_kind,
            state=state.value,
            source=evidence_record.source,
            payload=encoded,
        )

        values = {
            "product_id": product_id,
            "attribute_key": payload.key.value,
            "listing_id": evidence_record.source.listing_id,
            "payload_kind": payload_kind,
            "state": state.value,
            "source_kind": evidence_record.source.kind.value,
            "source_field": evidence_record.source.field,
            "text_span_start": (
                evidence_record.source.text_span[0]
                if evidence_record.source.text_span
                else None
            ),
            "text_span_end": (
                evidence_record.source.text_span[1]
                if evidence_record.source.text_span
                else None
            ),
            "raw_text": raw_text,
            "canonical_values": encoded.get("values"),
            "is_complete": encoded.get("is_complete"),
            "invalid_reason": encoded.get("reason"),
            "codec_version": CODEC_VERSION,
            "normalization_version": normalization_version,
            "last_generation": generation,
            "evidence_hash": digest,
        }

        statement = pg_insert(ProductAttributeEvidence).values(**values)

        if generation is None:
            statement = statement.on_conflict_do_nothing(
                index_elements=[
                    ProductAttributeEvidence.product_id,
                    ProductAttributeEvidence.evidence_hash,
                ]
            )
        else:
            statement = statement.on_conflict_do_update(
                index_elements=[
                    ProductAttributeEvidence.product_id,
                    ProductAttributeEvidence.evidence_hash,
                ],
                set_={"last_generation": statement.excluded.last_generation},
                where=or_(
                    ProductAttributeEvidence.last_generation.is_(None),
                    ProductAttributeEvidence.last_generation
                    < statement.excluded.last_generation,
                ),
            )

        await self.session.execute(statement)

    async def supersede_manual_evidence(
        self,
        product_id: UUID,
        evidence_hash: str,
        *,
        superseded_at: datetime,
    ) -> int:
        """Mark one manual evidence row superseded, retaining it as history."""
        if not isinstance(superseded_at, datetime):
            raise TypeError("superseded_at must be a datetime")

        result = await self.session.execute(
            update(ProductAttributeEvidence)
            .where(
                ProductAttributeEvidence.product_id == product_id,
                ProductAttributeEvidence.evidence_hash == evidence_hash,
                ProductAttributeEvidence.state == "manual",
                ProductAttributeEvidence.superseded_at.is_(None),
            )
            .values(superseded_at=superseded_at)
        )
        return result.rowcount or 0

    async def load_active_many(
        self,
        product_ids: Iterable[UUID],
        registries: Mapping[UUID, AttributeRegistry],
    ) -> dict[UUID, AttributeSet]:
        """Reconstruct several products' active evidence in two queries."""
        try:
            ids = tuple(dict.fromkeys(product_ids))
        except TypeError as exc:
            raise TypeError("product_ids must be iterable") from exc
        for product_id in ids:
            if not isinstance(product_id, UUID):
                raise TypeError("product_ids must contain UUID values")
        if not isinstance(registries, Mapping):
            raise TypeError("registries must be a mapping of product id to registry")
        if not ids:
            return {}

        generations = dict(
            (
                await self.session.execute(
                    select(Product.id, Product.normalization_generation).where(
                        Product.id.in_(ids)
                    )
                )
            ).all()
        )
        if not generations:
            return {}

        rows = (
            (
                await self.session.execute(
                    select(ProductAttributeEvidence)
                    .join(
                        Product,
                        Product.id == ProductAttributeEvidence.product_id,
                    )
                    .where(
                        ProductAttributeEvidence.product_id.in_(ids),
                        or_(
                            and_(
                                ProductAttributeEvidence.state == "manual",
                                ProductAttributeEvidence.superseded_at.is_(None),
                            ),
                            ProductAttributeEvidence.last_generation
                            == Product.normalization_generation,
                        ),
                    )
                    .order_by(
                        ProductAttributeEvidence.product_id,
                        ProductAttributeEvidence.attribute_key,
                        ProductAttributeEvidence.source_kind,
                        ProductAttributeEvidence.source_field,
                        ProductAttributeEvidence.listing_id,
                        ProductAttributeEvidence.text_span_start,
                        ProductAttributeEvidence.text_span_end,
                        ProductAttributeEvidence.state,
                        ProductAttributeEvidence.evidence_hash,
                    )
                )
            )
            .scalars()
            .all()
        )

        grouped: dict[UUID, list[Evidence[AttributeObservation]]] = {}
        for row in rows:
            grouped.setdefault(row.product_id, []).append(_row_to_evidence(row))

        reconstructed: dict[UUID, AttributeSet] = {}
        for product_id in ids:
            if product_id not in generations:
                continue
            registry = registries.get(product_id)
            if registry is None:
                raise ValueError(f"no registry supplied for product {product_id}")
            entries = tuple(
                AttributeEntry(
                    key=key,
                    resolution=Provenanced(evidence=tuple(group)),
                )
                for key, group in _group_by_key(grouped.get(product_id, ()))
            )
            reconstructed[product_id] = AttributeSet(
                registry=registry,
                entries=entries,
            )
        return reconstructed

    async def load_active(
        self,
        product_id: UUID,
        registry: AttributeRegistry,
    ) -> AttributeSet | None:
        """Reconstruct one product's AttributeSet from active evidence."""
        if not isinstance(registry, AttributeRegistry):
            raise TypeError("registry must be an AttributeRegistry")
        return (await self.load_active_many((product_id,), {product_id: registry})).get(
            product_id
        )
