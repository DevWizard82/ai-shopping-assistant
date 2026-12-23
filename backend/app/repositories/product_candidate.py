"""Bounded identifier-first product candidate discovery.

Retrieval is not a matching decision: it returns plausible existing products
and the schemes that found them. Attribute-based retrieval is deliberately not
implemented.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.normalization.identifiers import Gtin, IdentifierScheme, Mpn
from app.models import Product, ProductIdentifierClaim

__all__ = [
    "MAX_DISCOVERED_CANDIDATES",
    "MAX_MATCH_EVALUATION_CANDIDATES",
    "CandidateDiscoveryResult",
    "CandidateProduct",
    "ProductCandidateRepository",
]

# Discovery is hard-bounded; evaluation policy belongs to the matching stage.
MAX_DISCOVERED_CANDIDATES = 20
MAX_MATCH_EVALUATION_CANDIDATES = 5

_SCHEME_ORDER = {
    IdentifierScheme.GTIN: 0,
    IdentifierScheme.MPN: 1,
}


def _ordered_schemes(
    schemes: Iterable[IdentifierScheme],
) -> tuple[IdentifierScheme, ...]:
    unique = set(schemes)
    if not unique <= {IdentifierScheme.GTIN, IdentifierScheme.MPN}:
        raise ValueError("only GTIN and MPN retrieval provenance is supported")
    return tuple(sorted(unique, key=lambda scheme: _SCHEME_ORDER[scheme]))


@dataclass(frozen=True, slots=True)
class CandidateProduct:
    """A retrieved product and the identifier schemes that found it."""

    product_id: UUID
    matched_schemes: tuple[IdentifierScheme, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.product_id, UUID):
            raise TypeError("product_id must be a UUID")

        schemes = tuple(self.matched_schemes)
        if not schemes:
            raise ValueError("matched_schemes must not be empty")
        if len(set(schemes)) != len(schemes):
            raise ValueError("matched_schemes must be unique")
        object.__setattr__(self, "matched_schemes", _ordered_schemes(schemes))


@dataclass(frozen=True, slots=True)
class CandidateDiscoveryResult:
    """Bounded candidates plus an explicit completeness signal.

    ``overflowed`` means more than ``MAX_DISCOVERED_CANDIDATES`` were found and
    ``candidates`` is truncated. Consumers must not treat an incomplete result
    as establishing a unique match.
    """

    candidates: tuple[CandidateProduct, ...]
    is_complete: bool
    overflowed: bool

    def __post_init__(self) -> None:
        try:
            candidates = tuple(self.candidates)
        except TypeError as exc:
            raise TypeError("candidates must be iterable") from exc
        for candidate in candidates:
            if not isinstance(candidate, CandidateProduct):
                raise TypeError("candidates must contain CandidateProduct")
        ids = [candidate.product_id for candidate in candidates]
        if len(set(ids)) != len(ids):
            raise ValueError("candidates must be unique by product id")
        if len(candidates) > MAX_DISCOVERED_CANDIDATES:
            raise ValueError("candidates exceed the discovery limit")

        if not isinstance(self.is_complete, bool):
            raise TypeError("is_complete must be a bool")
        if not isinstance(self.overflowed, bool):
            raise TypeError("overflowed must be a bool")
        if self.overflowed and self.is_complete:
            raise ValueError("an overflowed result cannot be complete")

        object.__setattr__(self, "candidates", candidates)

    @property
    def is_empty(self) -> bool:
        return not self.candidates


class ProductCandidateRepository:
    """Identifier-first candidate lookup over existing catalogue products."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def discover(
        self,
        *,
        gtins: Iterable[Gtin] = (),
        mpns: Iterable[Mpn] = (),
    ) -> CandidateDiscoveryResult:
        gtin_values = set()
        for gtin in gtins:
            if not isinstance(gtin, Gtin):
                raise TypeError("gtins must contain Gtin values")
            gtin_values.add(gtin.canonical)

        mpn_pairs = set()
        for mpn in mpns:
            if not isinstance(mpn, Mpn):
                raise TypeError("mpns must contain Mpn values")
            # Unknown manufacturer scope is never used for retrieval.
            if mpn.manufacturer_key is not None:
                mpn_pairs.add((mpn.normalized, mpn.manufacturer_key))

        if not gtin_values and not mpn_pairs:
            return CandidateDiscoveryResult(
                candidates=(), is_complete=True, overflowed=False
            )

        gtin_ids: list[UUID] = []
        if gtin_values:
            gtin_ids = list(
                (
                    await self.session.execute(
                        select(ProductIdentifierClaim.product_id)
                        .join(Product, Product.id == ProductIdentifierClaim.product_id)
                        .where(
                            ProductIdentifierClaim.scheme == "gtin",
                            ProductIdentifierClaim.value.in_(gtin_values),
                            ProductIdentifierClaim.is_valid.is_(True),
                            Product.status == "active",
                        )
                        .distinct()
                        .order_by(ProductIdentifierClaim.product_id)
                        .limit(MAX_DISCOVERED_CANDIDATES + 1)
                    )
                )
                .scalars()
                .all()
            )

        mpn_ids: list[UUID] = []
        if mpn_pairs:
            pair_predicate = or_(
                *[
                    and_(
                        ProductIdentifierClaim.value == value,
                        ProductIdentifierClaim.manufacturer_scope == scope,
                    )
                    for value, scope in sorted(mpn_pairs)
                ]
            )
            mpn_ids = list(
                (
                    await self.session.execute(
                        select(ProductIdentifierClaim.product_id)
                        .join(Product, Product.id == ProductIdentifierClaim.product_id)
                        .where(
                            ProductIdentifierClaim.scheme == "mpn",
                            ProductIdentifierClaim.manufacturer_scope.is_not(None),
                            ProductIdentifierClaim.is_valid.is_(True),
                            pair_predicate,
                            Product.status == "active",
                        )
                        .distinct()
                        .order_by(ProductIdentifierClaim.product_id)
                        .limit(MAX_DISCOVERED_CANDIDATES + 1)
                    )
                )
                .scalars()
                .all()
            )

        merged: list[UUID] = []
        schemes: dict[UUID, set[IdentifierScheme]] = {}

        for product_id in gtin_ids:
            if product_id not in schemes:
                merged.append(product_id)
                schemes[product_id] = set()
            schemes[product_id].add(IdentifierScheme.GTIN)

        for product_id in mpn_ids:
            if product_id not in schemes:
                merged.append(product_id)
                schemes[product_id] = set()
            schemes[product_id].add(IdentifierScheme.MPN)

        overflowed = len(merged) > MAX_DISCOVERED_CANDIDATES
        bounded = merged[:MAX_DISCOVERED_CANDIDATES]

        return CandidateDiscoveryResult(
            candidates=tuple(
                CandidateProduct(
                    product_id=product_id,
                    matched_schemes=_ordered_schemes(schemes[product_id]),
                )
                for product_id in bounded
            ),
            is_complete=not overflowed,
            overflowed=overflowed,
        )
