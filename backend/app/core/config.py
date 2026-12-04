"""Environment-driven application settings."""

from functools import lru_cache
import json
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repository root (<repo>/backend/app/core/config.py -> <repo>)
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Centralized configuration loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "LakeHouseX"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api"

    # CORS (comma-separated string or JSON array in environment)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # PostgreSQL (populated via environment variables; no hardcoded secrets)
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: Optional[str] = None
    postgres_user: Optional[str] = None
    postgres_password: Optional[str] = None
    database_url: Optional[str] = None

    # MinIO Object Storage (populated via environment variables; no hardcoded secrets)
    minio_endpoint: str = "localhost:9000"
    minio_root_user: Optional[str] = None
    minio_root_password: Optional[str] = None
    minio_bucket_raw: str = "lakehousex-raw"
    minio_bucket_processed: str = "lakehousex-processed"
    minio_secure: bool = False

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
        """Return configured SQLAlchemy connection URI if credentials are available."""
        if self.database_url:
            return self.database_url
        if all([self.postgres_user, self.postgres_password, self.postgres_db]):
            return (
                f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            )
        return None


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
