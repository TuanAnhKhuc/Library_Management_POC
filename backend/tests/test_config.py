import pytest

from app.core.config import Settings


def test_rejects_default_jwt_secret_outside_development():
    with pytest.raises(ValueError):
        Settings(ENVIRONMENT="production", JWT_SECRET="change-me-in-dev")


def test_allows_default_jwt_secret_in_development():
    settings = Settings(ENVIRONMENT="development", JWT_SECRET="change-me-in-dev")
    assert settings.JWT_SECRET == "change-me-in-dev"


def test_allows_custom_jwt_secret_outside_development():
    settings = Settings(ENVIRONMENT="production", JWT_SECRET="a-real-secret")
    assert settings.JWT_SECRET == "a-real-secret"


def test_cors_origins_list_parses_comma_separated_values():
    settings = Settings(CORS_ORIGINS="http://a.example.com, http://b.example.com")
    assert settings.cors_origins_list == ["http://a.example.com", "http://b.example.com"]
