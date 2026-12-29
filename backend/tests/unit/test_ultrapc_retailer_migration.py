from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from migrations.versions import q8r9s0t1u2v3_seed_ultrapc_retailer as migration
from sqlalchemy import (
    Boolean,
    Column,
    MetaData,
    String,
    Table,
    Uuid,
    create_engine,
    select,
)


def _retailers_table(metadata: MetaData) -> Table:
    return Table(
        "retailers",
        metadata,
        Column("id", Uuid(), primary_key=True),
        Column("name", String(150), nullable=False, unique=True),
        Column("website_url", String(500)),
        Column("country_code", String(2)),
        Column("adapter_slug", String(50)),
        Column("is_active", Boolean(), nullable=False),
    )


def test_upgrade_seeds_default_and_is_idempotent():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    retailers = _retailers_table(metadata)
    metadata.create_all(engine)

    try:
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
                migration.upgrade()

            rows = connection.execute(select(retailers)).mappings().all()

        assert len(rows) == 1
        assert rows[0]["name"] == "UltraPC"
        assert rows[0]["website_url"] == "https://www.ultrapc.ma"
        assert rows[0]["country_code"] == "MA"
        assert rows[0]["adapter_slug"] == "ultrapc"
        assert rows[0]["is_active"] is True
    finally:
        engine.dispose()


def test_upgrade_does_not_reactivate_an_existing_disabled_retailer():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    retailers = _retailers_table(metadata)
    metadata.create_all(engine)
    retailer_id = uuid4()

    try:
        with engine.begin() as connection:
            connection.execute(
                retailers.insert().values(
                    id=retailer_id,
                    name="UltraPC",
                    adapter_slug="ultrapc",
                    is_active=False,
                )
            )
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()

            rows = connection.execute(select(retailers)).mappings().all()

        assert len(rows) == 1
        assert rows[0]["id"] == retailer_id
        assert rows[0]["is_active"] is False
    finally:
        engine.dispose()


def test_downgrade_removes_only_the_migration_seeded_retailer():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    retailers = _retailers_table(metadata)
    metadata.create_all(engine)

    try:
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
                migration.downgrade()

            rows = connection.execute(select(retailers)).all()

        assert rows == []
    finally:
        engine.dispose()
