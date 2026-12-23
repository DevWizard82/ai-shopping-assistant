"""Repository for the single ingestion decision per attempt.

Repositories never commit: the caller owns the ``AsyncSession`` transaction.
"""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ListingIngestionDecision

__all__ = ["ListingIngestionDecisionRepository"]

_OUTCOMES = frozenset({"attached", "provisional", "needs_review", "skipped", "failed"})


class ListingIngestionDecisionRepository:
    """Upsert exactly one decision for an attempt."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def record(
        self,
        attempt_id: UUID,
        *,
        outcome: str,
        listing_id: UUID | None = None,
        product_id: UUID | None = None,
        family_outcome: str | None = None,
        variant_outcome: str | None = None,
        relation: str | None = None,
        explanation: str | None = None,
        signals: Mapping[str, object] | None = None,
    ) -> ListingIngestionDecision:
        if not isinstance(attempt_id, UUID):
            raise TypeError("attempt_id must be a UUID")
        if outcome not in _OUTCOMES:
            raise ValueError(f"unknown ingestion outcome: {outcome!r}")
        for name, value in (("listing_id", listing_id), ("product_id", product_id)):
            if value is not None and not isinstance(value, UUID):
                raise TypeError(f"{name} must be a UUID or None")

        # Association invariants live here rather than in a CHECK constraint:
        # ON DELETE SET NULL must be able to null these references when the
        # listing or product is removed from the audit trail.
        if outcome in {"attached", "provisional"} and (
            listing_id is None or product_id is None
        ):
            raise ValueError(f"{outcome} requires both listing_id and product_id")
        if outcome == "needs_review" and listing_id is None:
            raise ValueError("needs_review requires listing_id")

        values = {
            "attempt_id": attempt_id,
            "listing_id": listing_id,
            "product_id": product_id,
            "outcome": outcome,
            "family_outcome": family_outcome,
            "variant_outcome": variant_outcome,
            "relation": relation,
            "explanation": explanation,
            "signals": dict(signals or {}),
        }

        statement = pg_insert(ListingIngestionDecision).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=[ListingIngestionDecision.attempt_id],
            set_={
                "listing_id": statement.excluded.listing_id,
                "product_id": statement.excluded.product_id,
                "outcome": statement.excluded.outcome,
                "family_outcome": statement.excluded.family_outcome,
                "variant_outcome": statement.excluded.variant_outcome,
                "relation": statement.excluded.relation,
                "explanation": statement.excluded.explanation,
                "signals": statement.excluded.signals,
                "updated_at": func.now(),
            },
        )
        await self.session.execute(statement)
        await self.session.flush()

        decision = await self.get_by_attempt(attempt_id)
        if decision is None:
            raise RuntimeError("decision upsert did not produce a row")
        # The Core upsert does not synchronize an already-loaded ORM instance.
        await self.session.refresh(decision)
        return decision

    async def get_by_attempt(self, attempt_id: UUID) -> ListingIngestionDecision | None:
        return await self.session.scalar(
            select(ListingIngestionDecision).where(
                ListingIngestionDecision.attempt_id == attempt_id
            )
        )
