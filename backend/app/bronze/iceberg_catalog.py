"""Apache Iceberg catalog configuration and namespace/snapshot utilities."""

import logging
from typing import Any, Optional

from app.core.config import Settings

logger = logging.getLogger(__name__)


def build_iceberg_catalog_configs(settings: Settings) -> dict[str, str]:
    """
    Build Spark SQL catalog configurations for Apache Iceberg backed by MinIO S3FileIO.

    Uses Iceberg's native S3FileIO exclusively (without mixing S3A configuration).
    """
    catalog = settings.iceberg_catalog_name
    prefix = f"spark.sql.catalog.{catalog}"

    configs: dict[str, str] = {
        "spark.sql.extensions": "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
        prefix: "org.apache.iceberg.spark.SparkCatalog",
        f"{prefix}.type": settings.iceberg_catalog_type,
        f"{prefix}.warehouse": settings.iceberg_warehouse_uri,
        f"{prefix}.io-impl": "org.apache.iceberg.aws.s3.S3FileIO",
        f"{prefix}.s3.endpoint": settings.minio_endpoint_url,
        f"{prefix}.s3.path-style-access": "true",
        f"{prefix}.client.region": settings.iceberg_s3_region,
    }

    if settings.iceberg_catalog_type.lower() == "jdbc":
        if settings.iceberg_jdbc_uri:
            configs[f"{prefix}.uri"] = settings.iceberg_jdbc_uri
        if settings.postgres_user:
            configs[f"{prefix}.jdbc.user"] = settings.postgres_user
        if settings.postgres_password:
            configs[f"{prefix}.jdbc.password"] = settings.postgres_password
        configs[f"{prefix}.jdbc.schema-version"] = "V1"

    if settings.minio_access_key:
        configs[f"{prefix}.s3.access-key-id"] = settings.minio_access_key
    if settings.minio_secret_key:
        configs[f"{prefix}.s3.secret-access-key"] = settings.minio_secret_key

    return configs


def format_full_table_name(catalog_name: str, namespace: str, table_name: str) -> str:
    """Return 3-part Iceberg SQL table identifier."""
    return f"{catalog_name}.{namespace}.{table_name}"


def ensure_namespace(spark: Any, catalog_name: str, namespace: str) -> None:
    """Create the workspace Iceberg namespace if it does not already exist."""
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {catalog_name}.{namespace}")
    logger.debug("Ensured Iceberg namespace '%s.%s'", catalog_name, namespace)


def get_table_snapshot_info(spark: Any, full_table_name: str) -> tuple[Optional[str], int]:
    """
    Query the Iceberg table's latest snapshot ID and verified row count.

    Raises if the table cannot be read back from the Iceberg catalog.
    """
    snap_rows = spark.sql(
        f"SELECT snapshot_id FROM {full_table_name}.snapshots ORDER BY committed_at DESC LIMIT 1"
    ).collect()
    snapshot_id = str(snap_rows[0]["snapshot_id"]) if snap_rows else None

    count_rows = spark.sql(f"SELECT COUNT(*) AS cnt FROM {full_table_name}").collect()
    total_count = int(count_rows[0]["cnt"]) if count_rows else 0
    return snapshot_id, total_count
