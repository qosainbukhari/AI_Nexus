from sqlalchemy.orm import configure_mappers

import ai_nexus.models  # noqa: F401
from ai_nexus.db.base import Base


def test_all_models_registered():
    expected_tables = {
        "users",
        "conversations",
        "messages",
        "api_keys",
        "usage_logs",
        "oauth_connections",
        "documents",
        "document_chunks",
    }

    assert set(Base.metadata.tables.keys()) == expected_tables


def test_orm_configuration():
    configure_mappers()


async def test_migrations_match_models(db_session):
    """The Alembic migrations must produce exactly what the models describe
    (otherwise `alembic revision --autogenerate` would find a difference)."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    def diff(sync_connection):
        context = MigrationContext.configure(
            sync_connection, opts={"compare_type": True}
        )
        return compare_metadata(context, Base.metadata)

    connection = await db_session.connection()
    differences = await connection.run_sync(diff)

    assert differences == []
