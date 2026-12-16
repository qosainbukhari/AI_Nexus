import pytest
from pydantic import ValidationError

from ai_nexus.core.config import Settings, get_settings

BASE = {
    "_env_file": None,
    "database_url": "postgresql://test:test@localhost/test_db",
    "jwt_secret_key": "k" * 64,
    "redis_url": "redis://localhost:6379/0",
}


def test_settings_valid_configuration():
    settings = Settings(**BASE, app_name="AI Nexus Test", debug=False)

    assert settings.app_name == "AI Nexus Test"
    assert settings.app_env == "development"
    assert settings.debug is False
    assert settings.groq_api_key is None
    assert settings.rate_limit_enabled is True


def test_settings_invalid_environment():
    with pytest.raises(ValidationError):
        Settings(**BASE, app_env="unknown")


def test_short_jwt_secret_rejected():
    with pytest.raises(ValidationError):
        Settings(**{**BASE, "jwt_secret_key": "short"})


def test_unknown_setting_rejected():
    with pytest.raises(ValidationError):
        Settings(**BASE, grok_api="typo")


def test_validation_errors_do_not_leak_secrets():
    with pytest.raises(ValidationError) as exc:
        Settings(**BASE, grok_api="gsk_super_secret_value")

    assert "gsk_super_secret_value" not in str(exc.value)


def test_rag_overlap_must_be_smaller_than_chunk():
    with pytest.raises(ValidationError):
        Settings(**BASE, rag_chunk_size=500, rag_chunk_overlap=500)


def test_settings_caching():
    get_settings.cache_clear()

    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()


def test_empty_optional_values_mean_unset():
    settings = Settings(**BASE, groq_api_key="", oauth_token_encryption_key="  ")

    assert settings.groq_api_key is None
    assert settings.oauth_token_encryption_key is None
