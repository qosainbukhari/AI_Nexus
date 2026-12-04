import pytest
from pydantic import ValidationError

from ai_nexus.core.config import Settings, get_settings

TEST_DATABASE_URL = "postgresql://test:test@localhost/test_db"


def test_settings_valid_configuration():
    settings = Settings(
        _env_file=None,
        app_name="AI Nexus Test",
        app_env="development",
        debug=False,
        database_url=TEST_DATABASE_URL,
    )

    assert settings.app_name == "AI Nexus Test"
    assert settings.app_env == "development"
    assert settings.debug is False


def test_settings_invalid_environment():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="unknown",
            database_url=TEST_DATABASE_URL,
        )


def test_settings_caching():
    get_settings.cache_clear()

    try:
        settings1 = get_settings()
        settings2 = get_settings()

        assert settings1 is settings2

    finally:
        get_settings.cache_clear()
