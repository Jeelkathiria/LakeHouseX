"""Configuration validation tests."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_defaults_and_prefix_normalization() -> None:
    """API prefix and log level are normalized cleanly."""
    settings = Settings(api_v1_prefix="api/v1/", log_level="debug")
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.log_level == "DEBUG"
    assert settings.is_production is False


def test_invalid_log_level_raises_validation_error() -> None:
    """Unsupported LOG_LEVEL fails Pydantic validation."""
    with pytest.raises(ValidationError):
        Settings(log_level="VERBOSE")


def test_invalid_environment_raises_validation_error() -> None:
    """Unsupported ENVIRONMENT fails Pydantic validation."""
    with pytest.raises(ValidationError):
        Settings(environment="invalid_env")  # type: ignore[arg-type]


def test_cors_origins_parsing() -> None:
    """CORS_ORIGINS parses both comma-separated and JSON array formats."""
    csv_settings = Settings(cors_origins="http://localhost:5173, https://example.com")
    assert csv_settings.cors_origins_list == [
        "http://localhost:5173",
        "https://example.com",
    ]

    json_settings = Settings(cors_origins='["http://localhost:5173", "http://localhost:3000"]')
    assert json_settings.cors_origins_list == [
        "http://localhost:5173",
        "http://localhost:3000",
    ]


def test_database_uri_construction_and_normalization() -> None:
    """Database URI normalizes postgresql:// to postgresql+psycopg:// and omits missing creds."""
    empty_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=None,
        postgres_user=None,
        postgres_password=None,
        postgres_db=None,
    )
    assert empty_settings.sqlalchemy_database_uri is None

    discrete = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=None,
        postgres_host="postgres",
        postgres_port=5432,
        postgres_db="lakehouse_db",
        postgres_user="lakehouse_user",
        postgres_password="secret_value",
    )
    assert (
        discrete.sqlalchemy_database_uri
        == "postgresql+psycopg://lakehouse_user:secret_value@postgres:5432/lakehouse_db"
    )

    normalized = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="postgresql://user:pass@localhost:5432/db",
    )
    assert (
        normalized.sqlalchemy_database_uri
        == "postgresql+psycopg://user:pass@localhost:5432/db"
    )

    special_char_pw = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="postgresql+psycopg://postgres:p@ss#word@localhost:5434/lakehouse_db?sslmode=prefer",
    )
    assert (
        special_char_pw.sqlalchemy_database_uri
        == "postgresql+psycopg://postgres:p%40ss%23word@localhost:5434/lakehouse_db?sslmode=prefer"
    )
