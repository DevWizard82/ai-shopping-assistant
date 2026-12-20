"""Repository for ingestion attempts and their processing leases.

Repositories never commit: the caller owns the ``AsyncSession`` transaction.

All lease comparisons use PostgreSQL ``clock_timestamp()`` rather than
``now()``, which is fixed at transaction start.
"""

from __future__ import annotations

import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IngestionAttempt

__all__ = [
    "DEFAULT_LEASE_SECONDS",
    "FingerprintMismatchError",
    "IngestionAttemptRepository",
]

DEFAULT_LEASE_SECONDS = 300
_MAX_LEASE_SECONDS = 86_400

_STAGE_RANK = {
    "association": 0,
    "normalization": 1,
    "finalization": 2,
    "done": 3,
}
_FINISH_STATUSES = frozenset({"succeeded", "failed"})


def _validate_lease(lease_seconds: int) -> int:
    if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int):
        raise TypeError("lease_seconds must be an int")
    if not 1 <= lease_seconds <= _MAX_LEASE_SECONDS:
        raise ValueError(f"lease_seconds must be between 1 and {_MAX_LEASE_SECONDS}")
    return lease_seconds


def _validate_token(worker_token: str) -> str:
    if not isinstance(worker_token, str) or not worker_token:
        raise ValueError("worker_token must be a non-empty string")
    return worker_token


def _validate_generation(claim_generation: int) -> int:
    if isinstance(claim_generation, bool) or not isinstance(claim_generation, int):
        raise TypeError("claim_generation must be an int")
    if claim_generation < 0:
        raise ValueError("claim_generation must be non-negative")
    return claim_generation


class FingerprintMismatchError(ValueError):
    """Raised when a retry presents a different extraction fingerprint."""

    def __init__(
        self,
        attempt_id: UUID,
        stored_fingerprint: str,
        provided_fingerprint: str,
    ):
        self.attempt_id = attempt_id
        self.stored_fingerprint = stored_fingerprint
        self.provided_fingerprint = provided_fingerprint
        super().__init__(
            "extraction fingerprint mismatch for attempt "
            f"{attempt_id}: stored {stored_fingerprint}, "
            f"provided {provided_fingerprint}"
        )


def _lease_interval(lease_seconds: int):
    return func.clock_timestamp() + timedelta(seconds=lease_seconds)


def _ownership(attempt_id: UUID, worker_token: str, claim_generation: int):
    return and_(
        IngestionAttempt.id == attempt_id,
        IngestionAttempt.worker_token == worker_token,
        IngestionAttempt.claim_generation == claim_generation,
        IngestionAttempt.status == "processing",
        IngestionAttempt.lease_expires_at > func.clock_timestamp(),
    )


class IngestionAttemptRepository:
    """Claim, renew, progress and finish attempts under fenced ownership."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def claim(
        self,
        observation_id: UUID,
        processor_version: str,
        *,
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
        retry: bool = False,
        extraction_fingerprint: str | None = None,
    ) -> IngestionAttempt | None:
        """Acquire ownership, or return ``None`` when none can be acquired.

        Claims pending attempts, explicitly retried failed attempts, and
        processing attempts whose lease expired. Succeeded attempts are never
        claimable.

        When ``extraction_fingerprint`` is supplied it is established on the
        first claim and must match on every later claim; a mismatch raises
        ``FingerprintMismatchError`` without changing the stored value.
        """
        if not isinstance(observation_id, UUID):
            raise TypeError("observation_id must be a UUID")
        if not isinstance(processor_version, str) or not processor_version.strip():
            raise ValueError("processor_version must be non-empty")
        if not isinstance(retry, bool):
            raise TypeError("retry must be a bool")
        if extraction_fingerprint is not None and (
            not isinstance(extraction_fingerprint, str)
            or len(extraction_fingerprint) != 64
        ):
            raise ValueError("extraction_fingerprint must be a 64-character hash")
        lease_seconds = _validate_lease(lease_seconds)
        version = processor_version.strip()

        await self.session.execute(
            pg_insert(IngestionAttempt)
            .values(
                observation_id=observation_id,
                processor_version=version,
                status="pending",
                stage="association",
                content_fingerprint=extraction_fingerprint,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    IngestionAttempt.observation_id,
                    IngestionAttempt.processor_version,
                ]
            )
        )

        claimable = [
            IngestionAttempt.status == "pending",
            and_(
                IngestionAttempt.status == "processing",
                IngestionAttempt.lease_expires_at <= func.clock_timestamp(),
            ),
        ]
        if retry:
            claimable.append(IngestionAttempt.status == "failed")

        fingerprint_guard = []
        values = {
            "status": "processing",
            "worker_token": secrets.token_hex(32),
            "lease_expires_at": _lease_interval(lease_seconds),
            "claim_generation": IngestionAttempt.claim_generation + 1,
            "error": None,
            "finished_at": None,
            "started_at": func.coalesce(
                IngestionAttempt.started_at, func.clock_timestamp()
            ),
        }
        if extraction_fingerprint is not None:
            fingerprint_guard.append(
                or_(
                    IngestionAttempt.content_fingerprint.is_(None),
                    IngestionAttempt.content_fingerprint == extraction_fingerprint,
                )
            )
            values["content_fingerprint"] = func.coalesce(
                IngestionAttempt.content_fingerprint, extraction_fingerprint
            )

        statement = (
            update(IngestionAttempt)
            .where(
                IngestionAttempt.observation_id == observation_id,
                IngestionAttempt.processor_version == version,
                or_(*claimable),
                *fingerprint_guard,
            )
            .values(**values)
            .returning(IngestionAttempt)
        )
        claimed = (await self.session.execute(statement)).scalar_one_or_none()
        if claimed is not None:
            return claimed

        if extraction_fingerprint is not None:
            existing = await self.get_by_key(observation_id, version)
            if (
                existing is not None
                and existing.content_fingerprint is not None
                and existing.content_fingerprint != extraction_fingerprint
            ):
                raise FingerprintMismatchError(
                    existing.id,
                    existing.content_fingerprint,
                    extraction_fingerprint,
                )
        return None

    async def renew(
        self,
        attempt_id: UUID,
        *,
        worker_token: str,
        claim_generation: int,
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
    ) -> IngestionAttempt | None:
        """Extend a live lease. An expired owner cannot resurrect it."""
        worker_token = _validate_token(worker_token)
        claim_generation = _validate_generation(claim_generation)
        lease_seconds = _validate_lease(lease_seconds)

        statement = (
            update(IngestionAttempt)
            .where(_ownership(attempt_id, worker_token, claim_generation))
            .values(lease_expires_at=_lease_interval(lease_seconds))
            .returning(IngestionAttempt)
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def owns(
        self,
        attempt_id: UUID,
        *,
        worker_token: str,
        claim_generation: int,
    ) -> bool:
        """Whether the caller currently holds an unexpired ownership."""
        worker_token = _validate_token(worker_token)
        claim_generation = _validate_generation(claim_generation)

        found = await self.session.scalar(
            select(IngestionAttempt.id).where(
                _ownership(attempt_id, worker_token, claim_generation)
            )
        )
        return found is not None

    async def lock_owned(
        self,
        attempt_id: UUID,
        *,
        worker_token: str,
        claim_generation: int,
    ) -> IngestionAttempt | None:
        """Lock an attempt owned by the caller until its transaction ends.

        Returns ``None`` unless the full ownership predicate matches. The
        caller's transaction retains the row lock; this method never commits,
        rolls back or opens a session.
        """
        worker_token = _validate_token(worker_token)
        claim_generation = _validate_generation(claim_generation)

        return await self.session.scalar(
            select(IngestionAttempt)
            .where(_ownership(attempt_id, worker_token, claim_generation))
            .with_for_update()
        )

    async def complete_normalization(
        self,
        attempt_id: UUID,
        *,
        worker_token: str,
        claim_generation: int,
    ) -> IngestionAttempt | None:
        """Atomically mark normalization complete and advance to finalization.

        Requires current unexpired ownership and a ``normalization`` stage.
        """
        worker_token = _validate_token(worker_token)
        claim_generation = _validate_generation(claim_generation)

        statement = (
            update(IngestionAttempt)
            .where(
                _ownership(attempt_id, worker_token, claim_generation),
                IngestionAttempt.stage == "normalization",
            )
            .values(stage="finalization", normalization_completed=True)
            .returning(IngestionAttempt)
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def advance_stage(
        self,
        attempt_id: UUID,
        *,
        worker_token: str,
        claim_generation: int,
        stage: str,
    ) -> IngestionAttempt | None:
        """Move forward to a later stage under current ownership."""
        if stage not in _STAGE_RANK:
            raise ValueError(f"unknown ingestion stage: {stage!r}")
        worker_token = _validate_token(worker_token)
        claim_generation = _validate_generation(claim_generation)

        current_rank = case(
            *[
                (IngestionAttempt.stage == name, rank)
                for name, rank in _STAGE_RANK.items()
            ],
            else_=-1,
        )
        statement = (
            update(IngestionAttempt)
            .where(
                _ownership(attempt_id, worker_token, claim_generation),
                current_rank < _STAGE_RANK[stage],
            )
            .values(stage=stage)
            .returning(IngestionAttempt)
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def finish(
        self,
        attempt_id: UUID,
        *,
        worker_token: str,
        claim_generation: int,
        status: str,
        extracted: object | None = None,
        field_status: object | None = None,
        content_fingerprint: str | None = None,
        error: str | None = None,
    ) -> IngestionAttempt | None:
        """Finalize under current ownership, clearing the lease.

        Success requires the attempt to be at the ``finalization`` stage.
        Failure preserves the current stage so a retry can resume.
        """
        if status not in _FINISH_STATUSES:
            raise ValueError(f"attempt cannot finish as {status!r}")
        if status == "succeeded" and error is not None:
            raise ValueError("a succeeded attempt must not carry an error")
        if content_fingerprint is not None and len(content_fingerprint) != 64:
            raise ValueError("content_fingerprint must be a 64-character hash")
        worker_token = _validate_token(worker_token)
        claim_generation = _validate_generation(claim_generation)

        values = {
            "status": status,
            "worker_token": None,
            "lease_expires_at": None,
            "finished_at": func.clock_timestamp(),
            "extracted": extracted,
            "field_status": field_status,
            "content_fingerprint": content_fingerprint,
            "error": error,
        }
        if status == "succeeded":
            values["stage"] = "done"

        statement = update(IngestionAttempt).where(
            _ownership(attempt_id, worker_token, claim_generation)
        )
        if status == "succeeded":
            statement = statement.where(IngestionAttempt.stage == "finalization")

        statement = statement.values(**values).returning(IngestionAttempt)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get(self, attempt_id: UUID) -> IngestionAttempt | None:
        return await self.session.get(IngestionAttempt, attempt_id)

    async def get_by_key(
        self,
        observation_id: UUID,
        processor_version: str,
    ) -> IngestionAttempt | None:
        return await self.session.scalar(
            select(IngestionAttempt).where(
                IngestionAttempt.observation_id == observation_id,
                IngestionAttempt.processor_version == processor_version,
            )
        )
