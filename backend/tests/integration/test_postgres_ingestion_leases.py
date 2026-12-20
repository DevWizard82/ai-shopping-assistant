import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from app.models import IngestionAttempt, Retailer
from app.repositories.ingestion_attempt import (
    FingerprintMismatchError,
    IngestionAttemptRepository,
)
from app.repositories.retailer_observation import RetailerObservationRepository

pytestmark = [pytest.mark.integration, pytest.mark.postgres]

OBSERVED_AT = datetime(2026, 1, 1, tzinfo=UTC)


async def _retailer(session) -> Retailer:
    retailer = Retailer(name=f"retailer-{uuid4()}", is_active=True)
    session.add(retailer)
    await session.flush()
    return retailer


async def _observation(session, retailer: Retailer):
    return await RetailerObservationRepository(session).record(
        retailer.id,
        source_kind="page",
        source_url="https://example.com/p",
        observed_at=OBSERVED_AT,
        status="success",
        raw_payload={"title": "x"},
    )


async def _expire(session, attempt_id) -> None:
    await session.execute(
        update(IngestionAttempt)
        .where(IngestionAttempt.id == attempt_id)
        .values(lease_expires_at=func.clock_timestamp() - timedelta(seconds=1))
    )
    await session.flush()


async def _fresh_attempt(session):
    retailer = await _retailer(session)
    observation = await _observation(session, retailer)
    repository = IngestionAttemptRepository(session)
    attempt = await repository.claim(observation.id, "v1")
    assert attempt is not None
    return repository, attempt


# --- Claiming -------------------------------------------------------------


async def test_pending_attempt_is_claimed(db_session):
    _, attempt = await _fresh_attempt(db_session)

    assert attempt.status == "processing"
    assert attempt.stage == "association"
    assert attempt.claim_generation == 1
    assert attempt.worker_token is not None
    assert len(attempt.worker_token) == 64
    assert attempt.lease_expires_at is not None


async def test_concurrent_claims_have_exactly_one_owner(session_factory):
    async with session_factory() as setup:
        retailer = await _retailer(setup)
        observation = await _observation(setup, retailer)
        await setup.commit()
        observation_id = observation.id

    async def claim():
        async with session_factory() as session:
            attempt = await IngestionAttemptRepository(session).claim(
                observation_id, "v1"
            )
            await session.commit()
            return attempt.id if attempt is not None else None

    results = await asyncio.gather(claim(), claim())

    assert len([result for result in results if result is not None]) == 1


async def test_failed_attempt_needs_explicit_retry(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    failed = await repository.finish(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        status="failed",
        error="boom",
    )

    assert await repository.claim(attempt.observation_id, "v1") is None

    failed_generation = failed.claim_generation
    failed_token = failed.worker_token
    retried = await repository.claim(attempt.observation_id, "v1", retry=True)

    assert retried is not None
    assert retried.id == attempt.id
    assert retried.claim_generation == failed_generation + 1
    assert retried.worker_token != failed_token
    assert retried.stage == "association"


async def test_expired_attempt_is_reclaimed_and_rotated(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    old_token = attempt.worker_token
    old_generation = attempt.claim_generation
    await _expire(db_session, attempt.id)

    reclaimed = await repository.claim(attempt.observation_id, "v1")

    assert reclaimed is not None
    assert reclaimed.id == attempt.id
    assert reclaimed.worker_token != old_token
    assert reclaimed.claim_generation == old_generation + 1


async def test_expired_owner_cannot_renew_or_own(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    await _expire(db_session, attempt.id)

    assert (
        await repository.renew(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
        )
        is None
    )
    assert (
        await repository.owns(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
        )
        is False
    )


async def test_succeeded_attempt_cannot_be_claimed(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    await repository.finish(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        status="succeeded",
    )

    assert await repository.claim(attempt.observation_id, "v1", retry=True) is None


# --- Stale ownership ------------------------------------------------------


async def test_stale_token_and_generation_are_fenced(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    old_token = attempt.worker_token
    old_generation = attempt.claim_generation
    await _expire(db_session, attempt.id)
    reclaimed = await repository.claim(attempt.observation_id, "v1")
    assert reclaimed is not None

    for token, generation in (
        (old_token, old_generation),
        (reclaimed.worker_token, old_generation),
    ):
        assert (
            await repository.renew(
                attempt.id, worker_token=token, claim_generation=generation
            )
            is None
        )
        assert (
            await repository.advance_stage(
                attempt.id,
                worker_token=token,
                claim_generation=generation,
                stage="normalization",
            )
            is None
        )
        assert (
            await repository.finish(
                attempt.id,
                worker_token=token,
                claim_generation=generation,
                status="succeeded",
            )
            is None
        )


# --- Stages ---------------------------------------------------------------


async def test_backwards_stage_is_rejected(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    advanced = await repository.advance_stage(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        stage="normalization",
    )
    assert advanced.stage == "normalization"

    backwards = await repository.advance_stage(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        stage="association",
    )
    assert backwards is None

    stored = await repository.get(attempt.id)
    assert stored.stage == "normalization"


async def test_invalid_stage_is_rejected(db_session):
    repository, attempt = await _fresh_attempt(db_session)

    with pytest.raises(ValueError, match="unknown ingestion stage"):
        await repository.advance_stage(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
            stage="matching",
        )


# --- Concurrency ----------------------------------------------------------


async def test_renew_races_reclaim_with_one_winner(session_factory):
    async with session_factory() as setup:
        retailer = await _retailer(setup)
        observation = await _observation(setup, retailer)
        attempt = await IngestionAttemptRepository(setup).claim(observation.id, "v1")
        await _expire(setup, attempt.id)
        await setup.commit()
        attempt_id = attempt.id
        token = attempt.worker_token
        generation = attempt.claim_generation
        observation_id = observation.id

    async def renew():
        async with session_factory() as session:
            result = await IngestionAttemptRepository(session).renew(
                attempt_id, worker_token=token, claim_generation=generation
            )
            await session.commit()
            return result is not None

    async def reclaim():
        async with session_factory() as session:
            result = await IngestionAttemptRepository(session).claim(
                observation_id, "v1"
            )
            await session.commit()
            return result is not None

    results = await asyncio.gather(renew(), reclaim())

    assert len([result for result in results if result]) == 1


async def test_row_lock_serializes_reclaim_during_t2(session_factory):
    async with session_factory() as owner:
        retailer = await _retailer(owner)
        observation = await _observation(owner, retailer)
        attempt = await IngestionAttemptRepository(owner).claim(observation.id, "v1")
        # Hold the attempt row lock, as a T2 transaction would.
        await owner.execute(
            select(IngestionAttempt)
            .where(IngestionAttempt.id == attempt.id)
            .with_for_update()
        )

        async with session_factory() as contender:
            await contender.execute(text("SET LOCAL lock_timeout = '250ms'"))
            with pytest.raises(DBAPIError):
                await IngestionAttemptRepository(contender).claim(observation.id, "v1")
            await contender.rollback()

        await _expire(owner, attempt.id)
        await owner.commit()

    async with session_factory() as retry:
        reclaimed = await IngestionAttemptRepository(retry).claim(observation.id, "v1")
        await retry.commit()

    assert reclaimed is not None
    assert reclaimed.id == attempt.id


# --- Transaction ownership ------------------------------------------------


async def test_repository_never_commits(db_session):
    retailer = await _retailer(db_session)
    observation = await _observation(db_session, retailer)
    attempt = await IngestionAttemptRepository(db_session).claim(observation.id, "v1")
    assert attempt is not None

    await db_session.rollback()

    assert (
        await db_session.scalar(select(func.count()).select_from(IngestionAttempt)) == 0
    )


# --- Invariant corrections ------------------------------------------------


async def test_succeeded_finish_requires_finalization_stage(db_session):
    repository, attempt = await _fresh_attempt(db_session)

    assert (
        await repository.finish(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
            status="succeeded",
        )
        is None
    )

    await repository.advance_stage(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        stage="normalization",
    )
    assert (
        await repository.finish(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
            status="succeeded",
        )
        is None
    )

    await repository.advance_stage(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        stage="finalization",
    )
    finished = await repository.finish(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        status="succeeded",
    )

    assert finished is not None
    assert finished.status == "succeeded"
    assert finished.stage == "done"
    assert finished.worker_token is None
    assert finished.lease_expires_at is None


async def test_failed_finish_preserves_stage(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    await repository.advance_stage(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        stage="normalization",
    )

    failed = await repository.finish(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        status="failed",
        error="boom",
    )

    assert failed is not None
    assert failed.status == "failed"
    assert failed.stage == "normalization"
    assert failed.worker_token is None
    assert failed.lease_expires_at is None


async def test_lock_owned_requires_full_ownership(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    token = attempt.worker_token
    generation = attempt.claim_generation

    assert (
        await repository.lock_owned(
            attempt.id, worker_token=token, claim_generation=generation
        )
        is not None
    )

    assert (
        await repository.lock_owned(
            attempt.id, worker_token="0" * 64, claim_generation=generation
        )
        is None
    )
    assert (
        await repository.lock_owned(
            attempt.id, worker_token=token, claim_generation=generation + 1
        )
        is None
    )

    await _expire(db_session, attempt.id)
    assert (
        await repository.lock_owned(
            attempt.id, worker_token=token, claim_generation=generation
        )
        is None
    )

    reclaimed = await repository.claim(attempt.observation_id, "v1")
    assert reclaimed is not None
    assert (
        await repository.lock_owned(
            attempt.id, worker_token=token, claim_generation=generation
        )
        is None
    )

    new_token = reclaimed.worker_token
    new_generation = reclaimed.claim_generation
    await repository.finish(
        reclaimed.id,
        worker_token=new_token,
        claim_generation=new_generation,
        status="failed",
    )
    assert (
        await repository.lock_owned(
            attempt.id,
            worker_token=new_token,
            claim_generation=new_generation,
        )
        is None
    )


async def test_lock_owned_blocks_reclaim_until_transaction_ends(session_factory):
    async with session_factory() as owner:
        retailer = await _retailer(owner)
        observation = await _observation(owner, retailer)
        repository = IngestionAttemptRepository(owner)
        attempt = await repository.claim(observation.id, "v1")
        locked = await repository.lock_owned(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation,
        )
        assert locked is not None

        async with session_factory() as contender:
            await contender.execute(text("SET LOCAL lock_timeout = '250ms'"))
            with pytest.raises(DBAPIError):
                await IngestionAttemptRepository(contender).claim(observation.id, "v1")
            await contender.rollback()

        await _expire(owner, attempt.id)
        await owner.commit()

    async with session_factory() as retry:
        reclaimed = await IngestionAttemptRepository(retry).claim(observation.id, "v1")
        await retry.commit()

    assert reclaimed is not None
    assert reclaimed.id == attempt.id


async def test_reclaim_preserves_stage(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    await repository.advance_stage(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        stage="normalization",
    )
    await _expire(db_session, attempt.id)

    reclaimed = await repository.claim(attempt.observation_id, "v1")

    assert reclaimed is not None
    assert reclaimed.stage == "normalization"


# --- Extraction fingerprint ----------------------------------------------


FINGERPRINT_A = "a" * 64
FINGERPRINT_B = "b" * 64


async def test_claim_persists_and_fences_fingerprint(db_session):
    retailer = await _retailer(db_session)
    observation = await _observation(db_session, retailer)
    repository = IngestionAttemptRepository(db_session)

    first = await repository.claim(
        observation.id, "v1", extraction_fingerprint=FINGERPRINT_A
    )
    assert first.content_fingerprint == FINGERPRINT_A

    await _expire(db_session, first.id)
    same = await repository.claim(
        observation.id, "v1", extraction_fingerprint=FINGERPRINT_A
    )
    assert same is not None
    assert same.content_fingerprint == FINGERPRINT_A

    await _expire(db_session, first.id)
    with pytest.raises(FingerprintMismatchError) as error:
        await repository.claim(
            observation.id, "v1", extraction_fingerprint=FINGERPRINT_B
        )

    stored = await repository.get(first.id)
    assert error.value.stored_fingerprint == FINGERPRINT_A
    assert error.value.provided_fingerprint == FINGERPRINT_B
    assert stored.content_fingerprint == FINGERPRINT_A


async def test_legacy_null_fingerprint_is_adopted(db_session):
    retailer = await _retailer(db_session)
    observation = await _observation(db_session, retailer)
    repository = IngestionAttemptRepository(db_session)

    legacy = await repository.claim(observation.id, "v1")
    assert legacy.content_fingerprint is None

    await _expire(db_session, legacy.id)
    adopted = await repository.claim(
        observation.id, "v1", extraction_fingerprint=FINGERPRINT_A
    )

    assert adopted is not None
    assert adopted.content_fingerprint == FINGERPRINT_A


async def test_complete_normalization_requires_current_ownership(db_session):
    repository, attempt = await _fresh_attempt(db_session)
    await repository.advance_stage(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
        stage="normalization",
    )

    assert (
        await repository.complete_normalization(
            attempt.id,
            worker_token="0" * 64,
            claim_generation=attempt.claim_generation,
        )
        is None
    )
    assert (
        await repository.complete_normalization(
            attempt.id,
            worker_token=attempt.worker_token,
            claim_generation=attempt.claim_generation + 1,
        )
        is None
    )

    completed = await repository.complete_normalization(
        attempt.id,
        worker_token=attempt.worker_token,
        claim_generation=attempt.claim_generation,
    )

    assert completed is not None
    assert completed.normalization_completed is True
    assert completed.stage == "finalization"


async def test_concurrent_claims_cannot_overwrite_fingerprint(session_factory):
    async with session_factory() as setup:
        retailer = await _retailer(setup)
        observation = await _observation(setup, retailer)
        attempt = await IngestionAttemptRepository(setup).claim(observation.id, "v1")
        await _expire(setup, attempt.id)
        await setup.commit()
        observation_id = observation.id

    async def claim(fingerprint):
        async with session_factory() as session:
            try:
                result = await IngestionAttemptRepository(session).claim(
                    observation_id, "v1", extraction_fingerprint=fingerprint
                )
                await session.commit()
                return fingerprint if result is not None else None
            except FingerprintMismatchError:
                await session.rollback()
                return None

    results = await asyncio.gather(claim(FINGERPRINT_A), claim(FINGERPRINT_B))
    winners = [result for result in results if result is not None]

    async with session_factory() as check:
        stored = await check.scalar(select(IngestionAttempt.content_fingerprint))

    assert len(winners) == 1
    assert stored == winners[0]
