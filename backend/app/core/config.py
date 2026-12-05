"""Environment-driven application configuration."""

from functools import lru_cache
import json
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote, unquote

from pydantic import AliasChoices, Field, field_validator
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

    # MinIO Object Storage (no hardcoded credentials)
    minio_endpoint: str = "localhost:9000"
    minio_access_key: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("MINIO_ACCESS_KEY", "MINIO_ROOT_USER"),
    )
    minio_secret_key: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("MINIO_SECRET_KEY", "MINIO_ROOT_PASSWORD"),
    )
    minio_bucket_raw: str = "lakehousex-raw"
    minio_bucket_lakehouse: str = "lakehousex-lakehouse"
    minio_secure: bool = False

    # File Ingestion Limits
    max_upload_size_bytes: int = 50 * 1024 * 1024  # 50 MB default
    upload_chunk_size_bytes: int = 1024 * 1024  # 1 MB streaming chunks
    preview_max_rows: int = 50
    schema_sample_limit: int = 5

    # Spark & Apache Iceberg Bronze Layer (Phase 3)
    spark_app_name: str = "LakeHouseX-Bronze"
    spark_connect_url: Optional[str] = "sc://localhost:15002"
    spark_master: str = "local[*]"
    spark_driver_memory: str = "2g"
    spark_jars_packages: str = (
        "org.apache.iceberg:iceberg-spark-runtime-4.0_2.13:1.12.0,"
        "org.apache.iceberg:iceberg-aws-bundle:1.12.0,"
        "org.postgresql:postgresql:42.7.5"
    )
    spark_staging_dir: str = str(ROOT_DIR / "data" / "bronze_staging")
    spark_container_staging_dir: str = "/data/bronze_staging"
    iceberg_catalog_name: str = "lhx_bronze"
    iceberg_catalog_type: str = "jdbc"
    iceberg_jdbc_schema: str = "iceberg_catalog"
    iceberg_warehouse_prefix: str = "warehouse"
    iceberg_s3_region: str = "us-east-1"
    bronze_processing_timeout_seconds: int = 300
    bronze_preview_max_rows: int = 100

    # Transformation Engine, Silver & Gold Lakehouse (Phases 4 & 5)
    transformation_preview_max_rows: int = 100
    transformation_rejected_db_limit: int = 5000
    silver_namespace_prefix: str = "silver_ws_"
    gold_namespace_prefix: str = "gold_ws_"
    transformation_staging_namespace: str = "lhx_transform_staging"

    # Apache Airflow Orchestration (Phase 6)
    airflow_base_url: str = "http://localhost:8080"
    airflow_username: Optional[str] = None
    airflow_password: Optional[str] = None
    airflow_dag_id: str = "lakehousex_medallion_pipeline"
    airflow_request_timeout_seconds: int = 30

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
        return "/" + value.strip().strip("/")

    @field_validator(
        "max_upload_size_bytes",
        "upload_chunk_size_bytes",
        "preview_max_rows",
        "schema_sample_limit",
        "bronze_processing_timeout_seconds",
        "bronze_preview_max_rows",
        "transformation_preview_max_rows",
        "transformation_rejected_db_limit",
        "airflow_request_timeout_seconds",
    )
    @classmethod
    def validate_positive_int(cls, value: int) -> int:
        """Ensure configured numeric limits are strictly positive."""
        if value <= 0:
            raise ValueError("Configuration limit must be greater than zero.")
        return value

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.environment == "production"

    @property
    def minio_endpoint_url(self) -> str:
        """Return full HTTP/HTTPS endpoint URL for Iceberg S3FileIO."""
        ep = self.minio_endpoint.strip()
        if ep.startswith("http://") or ep.startswith("https://"):
            return ep.rstrip("/")
        scheme = "https" if self.minio_secure else "http"
        return f"{scheme}://{ep}"

    @property
    def iceberg_warehouse_uri(self) -> str:
        """Return S3 warehouse URI for Apache Iceberg catalog."""
        prefix = self.iceberg_warehouse_prefix.strip("/")
        if prefix:
            return f"s3://{self.minio_bucket_lakehouse}/{prefix}"
        return f"s3://{self.minio_bucket_lakehouse}"

    @property
    def iceberg_jdbc_uri(self) -> Optional[str]:
        """Return PostgreSQL JDBC URI when using Iceberg JdbcCatalog locally."""
        if not self.postgres_db:
            return None
        return (
            f"jdbc:postgresql://{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            f"?currentSchema={self.iceberg_jdbc_schema}"
        )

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
