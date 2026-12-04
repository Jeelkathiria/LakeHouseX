"""Environment-driven application configuration."""

from functools import lru_cache
import json
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote, unquote

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve paths: <repo>/backend/app/core/config.py
BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Centralized configuration loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "LakeHouseX"
    app_version: str = "0.1.0"
    environment: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # PostgreSQL (populated via environment variables; no hardcoded secrets)
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: Optional[str] = None
    postgres_user: Optional[str] = None
    postgres_password: Optional[str] = None
    database_url: Optional[str] = None

    # Connection pooling
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800
    db_echo: bool = False

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Normalize and validate logging level names."""
        normalized = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return normalized

    @field_validator("api_v1_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure API prefix starts with a single leading slash and has no trailing slash."""
        cleaned = "/" + value.strip().strip("/")
        return cleaned

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.environment == "production"

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS_ORIGINS into a normalized list of origin strings."""
        raw = self.cors_origins.strip()
        if not raw:
            return []
        if raw.startswith("["):
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(origin).strip() for origin in parsed if str(origin).strip()]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def sqlalchemy_database_uri(self) -> Optional[str]:
        """Return normalized SQLAlchemy psycopg3 connection URI if configured."""
        if self.database_url:
            uri = self.database_url.strip()
            if uri.startswith("postgresql://"):
                uri = uri.replace("postgresql://", "postgresql+psycopg://", 1)
            if "://" in uri:
                scheme, rest = uri.split("://", 1)
                if "@" in rest:
                    userinfo, hostpart = rest.rsplit("@", 1)
                    if ":" in userinfo:
                        user, raw_pw = userinfo.split(":", 1)
                        safe_user = quote(unquote(user), safe="")
                        safe_pw = quote(unquote(raw_pw), safe="")
                        return f"{scheme}://{safe_user}:{safe_pw}@{hostpart}"
            return uri
        if all([self.postgres_user, self.postgres_password, self.postgres_db]):
            safe_user = quote(str(self.postgres_user), safe="")
            safe_pw = quote(str(self.postgres_password), safe="")
            return (
                f"postgresql+psycopg://{safe_user}:{safe_pw}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            )
        return None


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
