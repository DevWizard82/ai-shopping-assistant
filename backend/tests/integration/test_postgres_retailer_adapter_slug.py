from uuid import uuid4

import pytest
from sqlalchemy import text

from app.models import Retailer

pytestmark = [pytest.mark.integration, pytest.mark.postgres]


async def test_adapter_slug_column_is_nullable(engine):
    async with engine.connect() as connection:
        row = (
            await connection.execute(
                text(
                    "SELECT data_type, character_maximum_length, is_nullable "
                    "FROM information_schema.columns "
                    "WHERE table_name = 'retailers' AND column_name = 'adapter_slug'"
                )
            )
        ).one()

    assert row.data_type == "character varying"
    assert row.character_maximum_length == 50
    assert row.is_nullable == "YES"


async def test_retailer_adapter_slug_round_trip(db_session):
    without_adapter = Retailer(name=f"plain-{uuid4()}", is_active=True)
    with_adapter = Retailer(
        name=f"adapted-{uuid4()}",
        is_active=True,
        adapter_slug="fixture",
    )
    db_session.add_all([without_adapter, with_adapter])
    await db_session.flush()
    db_session.expunge_all()

    loaded_without = await db_session.get(Retailer, without_adapter.id)
    loaded_with = await db_session.get(Retailer, with_adapter.id)

    assert loaded_without.adapter_slug is None
    assert loaded_with.adapter_slug == "fixture"

    loaded_with.adapter_slug = "other"
    await db_session.flush()
    await db_session.refresh(loaded_with)
    assert loaded_with.adapter_slug == "other"
