"""Apache Iceberg Bronze table writer and verified read-back operations."""

from dataclasses import dataclass
import logging
from typing import Any, Optional
import uuid

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from app.bronze.bronze_reader import convert_spark_value
from app.bronze.iceberg_catalog import (
    ensure_namespace,
    format_full_table_name,
    get_table_snapshot_info,
)
from app.bronze.schema_mapping import spark_schema_to_json
from app.core.exceptions import SparkProcessingError

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BronzeWriteOutcome:
    """Verified outcome from writing and reading back an Iceberg Bronze table."""

    catalog_name: str
    namespace: str
    table_name: str
    full_table_name: str
    iceberg_format_version: int
    current_snapshot_id: Optional[str]
    records_written: int
    total_table_records: int
    schema_json: dict[str, Any]


def write_bronze_iceberg_table(
    *,
    spark: SparkSession,
    df: DataFrame,
    catalog_name: str,
    namespace: str,
    table_name: str,
    ingestion_job_id: uuid.UUID,
) -> BronzeWriteOutcome:
    """
    Create or append to an Apache Iceberg v2 Bronze table and verify read-back + snapshot.
    """
    full_table_name = format_full_table_name(catalog_name, namespace, table_name)
    ensure_namespace(spark, catalog_name, namespace)

    try:
        table_exists = spark.catalog.tableExists(full_table_name)
        previous_count = 0
        if not table_exists:
            (
                df.writeTo(full_table_name)
                .tableProperty("format-version", "2")
                .tableProperty("write.spark.accept-any-schema", "true")
                .create()
            )
            logger.info("Created Bronze Iceberg table '%s'", full_table_name)
        else:
            _, previous_count = get_table_snapshot_info(spark, full_table_name)
            (
                df.writeTo(full_table_name)
                .option("mergeSchema", "true")
                .append()
            )
            logger.info("Appended records to Bronze Iceberg table '%s'", full_table_name)

        # Verify Iceberg table can actually be read back and inspect snapshot metadata
        verified_df = spark.table(full_table_name)
        snapshot_id, total_table_records = get_table_snapshot_info(spark, full_table_name)
        records_written = (
            max(0, total_table_records - previous_count) if table_exists else total_table_records
        )
        schema_json = spark_schema_to_json(verified_df.schema)

        if snapshot_id is None:
            raise SparkProcessingError(
                f"Iceberg table '{full_table_name}' produced no verifiable snapshot.",
                code="iceberg_snapshot_missing",
                status_code=500,
            )

        return BronzeWriteOutcome(
            catalog_name=catalog_name,
            namespace=namespace,
            table_name=table_name,
            full_table_name=full_table_name,
            iceberg_format_version=2,
            current_snapshot_id=snapshot_id,
            records_written=records_written,
            total_table_records=total_table_records,
            schema_json=schema_json,
        )
    except SparkProcessingError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "Iceberg Bronze write/verification failed for '%s': %s",
            full_table_name,
            exc.__class__.__name__,
        )
        raise SparkProcessingError(
            "Failed to write or verify Apache Iceberg Bronze table.",
            code="iceberg_write_error",
            status_code=500,
        ) from exc


def read_bronze_table_preview(
    *,
    spark: SparkSession,
    catalog_name: str,
    namespace: str,
    table_name: str,
    limit: int,
    offset: int = 0,
) -> tuple[list[str], list[dict[str, Any]], int]:
    """Read a bounded slice of actual records from an Iceberg Bronze table."""
    full_table_name = format_full_table_name(catalog_name, namespace, table_name)
    try:
        if not spark.catalog.tableExists(full_table_name):
            raise SparkProcessingError(
                f"Iceberg table '{full_table_name}' does not exist in catalog.",
                code="iceberg_table_missing",
                status_code=404,
            )
        df = spark.table(full_table_name)
        total_count = df.count()
        columns = list(df.columns)
        ordered = df.orderBy(F.col("_lhx_ingested_at").asc(), F.col("_lhx_record_id").asc())
        collected = ordered.limit(offset + limit).collect()[offset:]
        records = [convert_spark_value(row) for row in collected]
        return columns, records, total_count
    except SparkProcessingError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed reading Bronze preview for '%s': %s", full_table_name, exc.__class__.__name__)
        raise SparkProcessingError(
            "Failed to read preview records from Apache Iceberg Bronze table.",
            code="iceberg_read_error",
            status_code=500,
        ) from exc
