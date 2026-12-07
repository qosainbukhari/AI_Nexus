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
    }

    assert set(Base.metadata.tables.keys()) == expected_tables


def test_orm_configuration():
    configure_mappers()
