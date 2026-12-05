"""Read-only Apache Iceberg Bronze table reader for Phase 4 transformations."""

from dataclasses import dataclass
import logging
from typing import Any, Optional

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from app.bronze.iceberg_catalog import format_full_table_name, get_table_snapshot_info
from app.bronze.schema_mapping import spark_schema_to_json
from app.core.exceptions import SparkProcessingError

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BronzeReadContext:
    """Metadata and Spark DataFrame loaded read-only from a Bronze Iceberg table."""

    df: DataFrame
    full_table_name: str
    snapshot_id: Optional[str]
    bronze_row_count: int
    business_columns: list[str]
    technical_columns: list[str]
    source_schema: dict[str, Any]
    missing_columns: list[str]
    unexpected_columns: list[str]


def read_bronze_table_for_transformation(
    *,
    spark: SparkSession,
    catalog_name: str,
    namespace: str,
    table_name: str,
    expected_columns: Optional[list[str]] = None,
    strict_columns: bool = False,
) -> BronzeReadContext:
    """
    Read a Bronze Apache Iceberg table safely without modifying Bronze storage or metadata.

    Supports missing/unexpected column detection and safe missing-column backfill (`NULL`)
    when `strict_columns=False`.
    """
    full_table_name = format_full_table_name(catalog_name, namespace, table_name)
    try:
        if not spark.catalog.tableExists(full_table_name):
            raise SparkProcessingError(
                f"Bronze Iceberg table '{full_table_name}' does not exist in catalog.",
                code="bronze_iceberg_missing",
                status_code=404,
            )

        snapshot_id, bronze_row_count = get_table_snapshot_info(spark, full_table_name)
        df = spark.table(full_table_name)
        all_cols = list(df.columns)
        technical_cols = [c for c in all_cols if c.startswith("_lhx_")]
        business_cols = [c for c in all_cols if not c.startswith("_lhx_")]
        source_schema = spark_schema_to_json(df.schema)

        missing_cols: list[str] = []
        unexpected_cols: list[str] = []
        if expected_columns:
            expected_set = set(expected_columns)
            actual_set = set(business_cols)
            missing_cols = [c for c in expected_columns if c not in actual_set]
            unexpected_cols = [c for c in business_cols if c not in expected_set]

            if missing_cols and strict_columns:
                raise SparkProcessingError(
                    f"Bronze table '{full_table_name}' is missing required column(s): {', '.join(missing_cols)}",
                    code="bronze_schema_mismatch",
                    status_code=422,
                )

            # Safe schema evolution tolerance: materialize missing expected columns as NULL string
            for missing in missing_cols:
                df = df.withColumn(missing, F.lit(None).cast("string"))
                business_cols.append(missing)

        return BronzeReadContext(
            df=df,
            full_table_name=full_table_name,
            snapshot_id=snapshot_id,
            bronze_row_count=bronze_row_count,
            business_columns=business_cols,
            technical_columns=technical_cols,
            source_schema=source_schema,
            missing_columns=missing_cols,
            unexpected_columns=unexpected_cols,
        )
    except SparkProcessingError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed reading Bronze Iceberg table '%s': %s", full_table_name, exc.__class__.__name__)
        raise SparkProcessingError(
            "Unable to read Bronze Iceberg table for transformation.",
            code="bronze_read_failed",
            status_code=500,
        ) from exc
