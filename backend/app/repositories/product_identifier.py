"""Repository for GTIN/MPN claims and their append-only evidence.

Repositories never commit: the caller owns the ``AsyncSession`` transaction.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import exists, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.normalization.attribute_codec import CODEC_VERSION, canonical_json
from app.domain.normalization.identifiers import (
    Gtin,
    GtinClaim,
    GtinRole,
    IdentifierScheme,
    InvalidIdentifier,
    Mpn,
    MpnClaim,
    VariantIdentifiers,
)
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)
from app.models import (
    Product,
    ProductIdentifierClaim,
    ProductIdentifierEvidence,
    ProductIdentifierObservation,
)

__all__ = [
    "ProductIdentifierRepository",
    "identifier_evidence_hash",
    "identifier_observation_hash",
]


def identifier_evidence_hash(
    *,
    scheme: str,
    value: str,
    role: str | None,
    manufacturer_scope: str | None,
    state: str,
    source: SourceRef,
    raw_text: str | None = None,
    codec_version: str = CODEC_VERSION,
) -> str:
    """SHA-256 of the canonical identifier-evidence identity."""
    document = {
        "scheme": scheme,
        "value": value,
        "role": role,
        "manufacturer_scope": manufacturer_scope,
        "state": state,
        "source": {
            "kind": source.kind.value,
            "field": source.field,
            "listing_id": str(source.listing_id) if source.listing_id else None,
            "span": list(source.text_span) if source.text_span else None,
        },
        "raw_text": raw_text,
        "codec_version": codec_version,
    }
    return hashlib.sha256(canonical_json(document).encode("utf-8")).hexdigest()


def identifier_observation_hash(
    *,
    scheme: str,
    original_value: str,
    reason: str,
    source: SourceRef,
    codec_version: str = CODEC_VERSION,
) -> str:
    """SHA-256 of a rejected identifier observation's identity."""
    document = {
        "scheme": scheme,
        "original_value": original_value,
        "reason": reason,
        "source": {
            "kind": source.kind.value,
            "field": source.field,
            "listing_id": str(source.listing_id) if source.listing_id else None,
            "span": list(source.text_span) if source.text_span else None,
        },
        "codec_version": codec_version,
    }
    return hashlib.sha256(canonical_json(document).encode("utf-8")).hexdigest()


class ProductIdentifierRepository:
    """Persistence for identifier claims and identifier evidence."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _claim_id(
        self,
        product_id: UUID,
        scheme: str,
        value: str,
        *,
        role: str | None = None,
        manufacturer_scope: str | None = None,
    ) -> UUID | None:
        statement = select(ProductIdentifierClaim.id).where(
            ProductIdentifierClaim.product_id == product_id,
            ProductIdentifierClaim.scheme == scheme,
            ProductIdentifierClaim.value == value,
        )
        if scheme == "gtin":
            statement = statement.where(ProductIdentifierClaim.role == role)
        elif manufacturer_scope is None:
            statement = statement.where(
                ProductIdentifierClaim.manufacturer_scope.is_(None)
            )
        else:
            statement = statement.where(
                ProductIdentifierClaim.manufacturer_scope == manufacturer_scope
            )
        return await self.session.scalar(statement)

    async def _upsert_claim(
        self,
        *,
        values: dict,
        index_elements: list,
        index_where,
    ) -> UUID:
        statement = pg_insert(ProductIdentifierClaim).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=index_elements,
            index_where=index_where,
            set_={
                "original_value": statement.excluded.original_value,
                "is_valid": statement.excluded.is_valid,
                "normalization_version": statement.excluded.normalization_version,
                "last_generation": statement.excluded.last_generation,
                "updated_at": func.now(),
            },
            where=or_(
                ProductIdentifierClaim.last_generation.is_(None),
                ProductIdentifierClaim.last_generation
                < statement.excluded.last_generation,
            ),
        )
        await self.session.execute(statement)

        claim_id = await self._claim_id(
            values["product_id"],
            values["scheme"],
            values["value"],
            role=values.get("role"),
            manufacturer_scope=values.get("manufacturer_scope"),
        )
        if claim_id is None:
            raise RuntimeError("identifier claim upsert did not produce a row")
        return claim_id

    async def upsert_gtin_claim(
        self,
        product_id: UUID,
        gtin: Gtin,
        role: GtinRole,
        *,
        is_valid: bool,
        normalization_version: str,
        generation: int,
    ) -> UUID:
        if not isinstance(gtin, Gtin):
            raise TypeError("gtin must be a Gtin")
        if not isinstance(role, GtinRole):
            raise TypeError("role must be a GtinRole")

        return await self._upsert_claim(
            values={
                "product_id": product_id,
                "scheme": "gtin",
                "value": gtin.canonical,
                "original_value": gtin.original,
                "role": role.value,
                "manufacturer_scope": None,
                "is_valid": is_valid,
                "normalization_version": normalization_version,
                "last_generation": generation,
            },
            index_elements=[
                ProductIdentifierClaim.product_id,
                ProductIdentifierClaim.value,
                ProductIdentifierClaim.role,
            ],
            index_where=text("scheme = 'gtin'"),
        )

    async def upsert_mpn_claim(
        self,
        product_id: UUID,
        mpn: Mpn,
        *,
        is_valid: bool,
        normalization_version: str,
        generation: int,
    ) -> UUID:
        if not isinstance(mpn, Mpn):
            raise TypeError("mpn must be an Mpn")

        scope = mpn.manufacturer_key
        return await self._upsert_claim(
            values={
                "product_id": product_id,
                "scheme": "mpn",
                "value": mpn.normalized,
                "original_value": mpn.original,
                "role": None,
                "manufacturer_scope": scope,
                "is_valid": is_valid,
                "normalization_version": normalization_version,
                "last_generation": generation,
            },
            index_elements=(
                [
                    ProductIdentifierClaim.product_id,
                    ProductIdentifierClaim.value,
                    ProductIdentifierClaim.manufacturer_scope,
                ]
                if scope is not None
                else [
                    ProductIdentifierClaim.product_id,
                    ProductIdentifierClaim.value,
                ]
            ),
            index_where=(
                text("scheme = 'mpn' AND manufacturer_scope IS NOT NULL")
                if scope is not None
                else text("scheme = 'mpn' AND manufacturer_scope IS NULL")
            ),
        )

    async def record_evidence(
        self,
        identifier_id: UUID,
        *,
        state: ValueState,
        source: SourceRef,
        raw_text: str | None = None,
        generation: int | None,
    ) -> str:
        """Insert identifier evidence idempotently and return its hash."""
        if not isinstance(source, SourceRef):
            raise TypeError("source must be a SourceRef")
        state = ValueState(state)

        if state is ValueState.MANUAL:
            if generation is not None:
                raise ValueError("manual evidence must not carry a generation")
        elif generation is None:
            raise ValueError("non-manual evidence requires a generation")

        claim = await self.session.get(ProductIdentifierClaim, identifier_id)
        if claim is None:
            raise LookupError(f"identifier claim not found: {identifier_id}")

        digest = identifier_evidence_hash(
            scheme=claim.scheme,
            value=claim.value,
            role=claim.role,
            manufacturer_scope=claim.manufacturer_scope,
            state=state.value,
            source=source,
            raw_text=raw_text,
        )

        statement = pg_insert(ProductIdentifierEvidence).values(
            identifier_id=identifier_id,
            state=state.value,
            source_kind=source.kind.value,
            source_field=source.field,
            listing_id=source.listing_id,
            text_span_start=source.text_span[0] if source.text_span else None,
            text_span_end=source.text_span[1] if source.text_span else None,
            raw_text=raw_text,
            codec_version=CODEC_VERSION,
            evidence_hash=digest,
            generation=generation,
        )
        if state is ValueState.MANUAL:
            statement = statement.on_conflict_do_nothing(
                index_elements=[
                    ProductIdentifierEvidence.identifier_id,
                    ProductIdentifierEvidence.evidence_hash,
                ]
            )
        else:
            statement = statement.on_conflict_do_update(
                index_elements=[
                    ProductIdentifierEvidence.identifier_id,
                    ProductIdentifierEvidence.evidence_hash,
                ],
                set_={"generation": statement.excluded.generation},
                where=or_(
                    ProductIdentifierEvidence.generation.is_(None),
                    ProductIdentifierEvidence.generation
                    < statement.excluded.generation,
                ),
            )
        await self.session.execute(statement)

        return digest

    async def record_observation(
        self,
        product_id: UUID,
        invalid: InvalidIdentifier,
        *,
        source: SourceRef,
        generation: int,
        normalization_version: str,
    ) -> str:
        """Persist a rejected identifier observation idempotently."""
        if not isinstance(invalid, InvalidIdentifier):
            raise TypeError("invalid must be an InvalidIdentifier")
        if not isinstance(source, SourceRef):
            raise TypeError("source must be a SourceRef")

        digest = identifier_observation_hash(
            scheme=invalid.scheme.value,
            original_value=invalid.original,
            reason=invalid.reason,
            source=source,
        )

        statement = pg_insert(ProductIdentifierObservation).values(
            product_id=product_id,
            listing_id=source.listing_id,
            scheme=invalid.scheme.value,
            original_value=invalid.original,
            reason=invalid.reason,
            source_kind=source.kind.value,
            source_field=source.field,
            text_span_start=source.text_span[0] if source.text_span else None,
            text_span_end=source.text_span[1] if source.text_span else None,
            normalization_version=normalization_version,
            generation=generation,
            observation_hash=digest,
        )
        statement = statement.on_conflict_do_update(
            index_elements=[
                ProductIdentifierObservation.product_id,
                ProductIdentifierObservation.observation_hash,
            ],
            set_={"generation": statement.excluded.generation},
            where=(
                ProductIdentifierObservation.generation < statement.excluded.generation
            ),
        )
        await self.session.execute(statement)

        return digest

    async def supersede_manual_evidence(
        self,
        identifier_id: UUID,
        evidence_hash: str,
        *,
        superseded_at: datetime,
    ) -> int:
        if not isinstance(superseded_at, datetime):
            raise TypeError("superseded_at must be a datetime")

        result = await self.session.execute(
            update(ProductIdentifierEvidence)
            .where(
                ProductIdentifierEvidence.identifier_id == identifier_id,
                ProductIdentifierEvidence.evidence_hash == evidence_hash,
                ProductIdentifierEvidence.state == "manual",
                ProductIdentifierEvidence.superseded_at.is_(None),
            )
            .values(superseded_at=superseded_at)
        )
        return result.rowcount or 0

    async def load_active_many(
        self,
        product_ids: Iterable[UUID],
    ) -> dict[UUID, VariantIdentifiers]:
        """Reconstruct active identifiers for several products.

        Uses four bounded SELECTs (product generations, claims, evidence,
        observations) regardless of claim count.
        """
        try:
            ids = tuple(dict.fromkeys(product_ids))
        except TypeError as exc:
            raise TypeError("product_ids must be an iterable of UUID") from exc
        for product_id in ids:
            if not isinstance(product_id, UUID):
                raise TypeError("product_ids must contain UUID values")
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

        manual_claim = exists(
            select(1).where(
                ProductIdentifierEvidence.identifier_id == ProductIdentifierClaim.id,
                ProductIdentifierEvidence.state == "manual",
                ProductIdentifierEvidence.superseded_at.is_(None),
            )
        )
        claims = list(
            (
                await self.session.execute(
                    select(ProductIdentifierClaim)
                    .join(Product, Product.id == ProductIdentifierClaim.product_id)
                    .where(
                        ProductIdentifierClaim.product_id.in_(ids),
                        or_(
                            ProductIdentifierClaim.last_generation
                            == Product.normalization_generation,
                            manual_claim,
                        ),
                    )
                    .order_by(
                        ProductIdentifierClaim.product_id,
                        ProductIdentifierClaim.scheme,
                        ProductIdentifierClaim.value,
                        ProductIdentifierClaim.role,
                        ProductIdentifierClaim.manufacturer_scope,
                    )
                )
            )
            .scalars()
            .all()
        )

        claim_ids = [claim.id for claim in claims]
        evidence_by_claim: dict[UUID, list[ProductIdentifierEvidence]] = {}
        if claim_ids:
            evidence_rows = (
                (
                    await self.session.execute(
                        select(ProductIdentifierEvidence)
                        .join(
                            ProductIdentifierClaim,
                            ProductIdentifierClaim.id
                            == ProductIdentifierEvidence.identifier_id,
                        )
                        .join(
                            Product,
                            Product.id == ProductIdentifierClaim.product_id,
                        )
                        .where(
                            ProductIdentifierEvidence.identifier_id.in_(claim_ids),
                            ProductIdentifierEvidence.superseded_at.is_(None),
                            or_(
                                ProductIdentifierEvidence.state == "manual",
                                ProductIdentifierEvidence.generation
                                == Product.normalization_generation,
                            ),
                        )
                        .order_by(
                            ProductIdentifierEvidence.identifier_id,
                            ProductIdentifierEvidence.source_kind,
                            ProductIdentifierEvidence.source_field,
                            ProductIdentifierEvidence.listing_id,
                            ProductIdentifierEvidence.text_span_start,
                            ProductIdentifierEvidence.text_span_end,
                            ProductIdentifierEvidence.state,
                            ProductIdentifierEvidence.evidence_hash,
                        )
                    )
                )
                .scalars()
                .all()
            )
            for row in evidence_rows:
                evidence_by_claim.setdefault(row.identifier_id, []).append(row)

        observations = (
            (
                await self.session.execute(
                    select(ProductIdentifierObservation)
                    .join(
                        Product,
                        Product.id == ProductIdentifierObservation.product_id,
                    )
                    .where(
                        ProductIdentifierObservation.product_id.in_(ids),
                        ProductIdentifierObservation.generation
                        == Product.normalization_generation,
                    )
                    .order_by(
                        ProductIdentifierObservation.product_id,
                        ProductIdentifierObservation.scheme,
                        ProductIdentifierObservation.original_value,
                        ProductIdentifierObservation.source_kind,
                        ProductIdentifierObservation.source_field,
                        ProductIdentifierObservation.listing_id,
                        ProductIdentifierObservation.text_span_start,
                        ProductIdentifierObservation.text_span_end,
                        ProductIdentifierObservation.observation_hash,
                    )
                )
            )
            .scalars()
            .all()
        )

        gtin_claims: dict[UUID, list[GtinClaim]] = {
            product_id: [] for product_id in ids
        }
        mpn_claims: dict[UUID, list[MpnClaim]] = {product_id: [] for product_id in ids}
        rejected: dict[UUID, list[Evidence[InvalidIdentifier]]] = {
            product_id: [] for product_id in ids
        }

        for claim in claims:
            rows = evidence_by_claim.get(claim.id, [])
            sources = tuple(
                SourceRef(
                    kind=SourceKind(row.source_kind),
                    field=row.source_field,
                    listing_id=row.listing_id,
                    text_span=(
                        (row.text_span_start, row.text_span_end)
                        if row.text_span_start is not None
                        else None
                    ),
                )
                for row in rows
            )

            if claim.scheme == "gtin":
                try:
                    gtin = Gtin.parse(claim.original_value)
                except ValueError:
                    gtin = None
                if gtin is None or gtin.canonical != claim.value:
                    if sources:
                        rejected[claim.product_id].append(
                            Evidence(
                                value=InvalidIdentifier(
                                    IdentifierScheme.GTIN,
                                    claim.original_value,
                                    "invalid GTIN claim",
                                ),
                                state=ValueState.UNKNOWN,
                                source=sources[0],
                            )
                        )
                    continue
                if not sources:
                    raise ValueError(
                        f"active GTIN claim has no evidence: {claim.value}"
                    )
                gtin_claims[claim.product_id].append(
                    GtinClaim(
                        gtin,
                        GtinRole(claim.role),
                        tuple(
                            Evidence(
                                value=gtin,
                                state=ValueState(row.state),
                                source=source,
                            )
                            for row, source in zip(rows, sources)
                        ),
                    )
                )
            else:
                mpn = Mpn(claim.original_value, claim.manufacturer_scope)
                if mpn.normalized != claim.value:
                    raise ValueError(f"stored MPN value is inconsistent: {claim.value}")
                if not sources:
                    raise ValueError(f"active MPN claim has no evidence: {claim.value}")
                mpn_claims[claim.product_id].append(
                    MpnClaim(
                        mpn,
                        tuple(
                            Evidence(
                                value=mpn,
                                state=ValueState(row.state),
                                source=source,
                            )
                            for row, source in zip(rows, sources)
                        ),
                    )
                )

        for row in observations:
            rejected[row.product_id].append(
                Evidence(
                    value=InvalidIdentifier(
                        IdentifierScheme(row.scheme),
                        row.original_value,
                        row.reason,
                    ),
                    state=ValueState.UNKNOWN,
                    source=SourceRef(
                        kind=SourceKind(row.source_kind),
                        field=row.source_field,
                        listing_id=row.listing_id,
                        text_span=(
                            (row.text_span_start, row.text_span_end)
                            if row.text_span_start is not None
                            else None
                        ),
                    ),
                )
            )

        return {
            product_id: VariantIdentifiers(
                gtin_claims=tuple(gtin_claims[product_id]),
                mpn_claims=tuple(mpn_claims[product_id]),
                rejected=tuple(rejected[product_id]),
            )
            for product_id in ids
            if product_id in generations
        }

    async def load_active(self, product_id: UUID) -> VariantIdentifiers | None:
        """Reconstruct one product's active identifiers."""
        if not isinstance(product_id, UUID):
            raise TypeError("product_id must be a UUID")
        return (await self.load_active_many((product_id,))).get(product_id)
