"""Spark + Apache Iceberg writer and reader for Silver and Rejected tables."""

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
from app.bronze.processing_utils import sanitize_identifier
from app.bronze.schema_mapping import spark_schema_to_json
from app.bronze.spark_session import SparkSessionManager, spark_session_manager
from app.core.config import Settings, get_settings
from app.core.exceptions import SparkProcessingError

logger = logging.getLogger(__name__)

# Bronze-specific source metadata columns dropped in Silver to avoid redundant duplication
_BRONZE_ONLY_METADATA_COLS = {
    "_lhx_ingestion_job_id",
    "_lhx_ingested_at",
    "_lhx_source_file",
    "_lhx_source_checksum",
    "_lhx_schema_version",
}


def build_silver_namespace(workspace_id: uuid.UUID) -> str:
    """Return isolated Iceberg namespace for Silver tables in a workspace."""
    return f"silver_ws_{workspace_id.hex}"


def build_rejected_namespace(workspace_id: uuid.UUID) -> str:
    """Return isolated Iceberg namespace for Rejected tables in a workspace."""
    return f"rejected_ws_{workspace_id.hex}"


def build_silver_table_name(dataset_name: str, dataset_id: uuid.UUID) -> str:
    """Return deterministic, collision-safe Silver Iceberg table name."""
    base = sanitize_identifier(dataset_name, max_length=75)
    return f"silver_{base}_{dataset_id.hex[:8]}"


def build_rejected_table_name(dataset_name: str, dataset_id: uuid.UUID) -> str:
    """Return deterministic, collision-safe Rejected Iceberg table name."""
    base = sanitize_identifier(dataset_name, max_length=72)
    return f"rejected_{base}_{dataset_id.hex[:8]}"


@dataclass(slots=True)
class SilverWriteOutcome:
    """Verified outcome from writing valid Silver and Rejected Iceberg tables."""

    catalog_name: str
    silver_namespace: str
    silver_table_name: str
    silver_full_table_name: str
    silver_snapshot_id: Optional[str]
    silver_record_count: int
    silver_schema_json: dict[str, Any]
    rejected_full_table_name: str
    rejected_snapshot_id: Optional[str]
    rejected_record_count: int


class SilverSparkService:
    """Manages Apache Iceberg v2 Silver and Rejected record tables in MinIO."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        spark_manager: Optional[SparkSessionManager] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._spark_manager = spark_manager or spark_session_manager

    def write_silver_and_rejected(
        self,
        *,
        catalog_name: str,
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        dataset_name: str,
        valid_df: DataFrame,
        rejected_df: DataFrame,
        rejected_count: int,
        write_mode: str = "overwrite",
        silver_namespace: Optional[str] = None,
        silver_table_name: Optional[str] = None,
    ) -> SilverWriteOutcome:
        """
        Write transformed valid records to a Silver Iceberg v2 table and
        quarantined rows to a separate Rejected Iceberg v2 table.
        """
        spark: SparkSession = self._spark_manager.get_or_create()
        s_ns = silver_namespace or build_silver_namespace(workspace_id)
        s_tbl = silver_table_name or build_silver_table_name(dataset_name, dataset_id)
        s_full = format_full_table_name(catalog_name, s_ns, s_tbl)

        r_ns = build_rejected_namespace(workspace_id)
        r_tbl = build_rejected_table_name(dataset_name, dataset_id)
        r_full = format_full_table_name(catalog_name, r_ns, r_tbl)

        # Keep concise Silver lineage (_lhx_record_id, _lhx_dataset_id, _lhx_workspace_id,
        # _lhx_transformation_run_id, _lhx_processed_at, _lhx_source_snapshot_id)
        drop_cols = [c for c in _BRONZE_ONLY_METADATA_COLS if c in valid_df.columns]
        silver_df = valid_df.drop(*drop_cols) if drop_cols else valid_df

        try:
            ensure_namespace(spark, catalog_name, s_ns)
            if write_mode.lower() == "append" and spark.catalog.tableExists(s_full):
                (
                    silver_df.writeTo(s_full)
                    .option("mergeSchema", "true")
                    .append()
                )
            else:
                (
                    silver_df.writeTo(s_full)
                    .tableProperty("format-version", "2")
                    .tableProperty("write.spark.accept-any-schema", "true")
                    .createOrReplace()
                )

            verified_silver = spark.table(s_full)
            s_snap, s_count = get_table_snapshot_info(spark, s_full)
            s_schema = spark_schema_to_json(verified_silver.schema)

            # Write separate Rejected Iceberg table cleanly without mixing into Silver
            ensure_namespace(spark, catalog_name, r_ns)
            (
                rejected_df.writeTo(r_full)
                .tableProperty("format-version", "2")
                .tableProperty("write.spark.accept-any-schema", "true")
                .createOrReplace()
            )
            r_snap, r_count = get_table_snapshot_info(spark, r_full)

            logger.info(
                "Committed Silver Iceberg '%s' (%s rows, snapshot=%s) & Rejected '%s' (%s rows)",
                s_full,
                s_count,
                s_snap,
                r_full,
                r_count,
            )
            return SilverWriteOutcome(
                catalog_name=catalog_name,
                silver_namespace=s_ns,
                silver_table_name=s_tbl,
                silver_full_table_name=s_full,
                silver_snapshot_id=s_snap,
                silver_record_count=s_count,
                silver_schema_json=s_schema,
                rejected_full_table_name=r_full,
                rejected_snapshot_id=r_snap,
                rejected_record_count=max(r_count, rejected_count) if r_count == 0 and rejected_count > 0 else r_count,
            )
        except SparkProcessingError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed writing Silver/Rejected Iceberg table: %s", exc.__class__.__name__)
            raise SparkProcessingError(
                "Failed to write Silver Apache Iceberg table.",
                code="silver_iceberg_write_error",
                status_code=500,
            ) from exc

    def preview_iceberg_table(
        self,
        *,
        catalog_name: str,
        namespace: str,
        table_name: str,
        limit: int,
        offset: int = 0,
    ) -> tuple[list[str], list[dict[str, Any]], int]:
        """Read a bounded slice of records directly from a Silver or Gold Iceberg table."""
        spark = self._spark_manager.get_or_create()
        full_name = format_full_table_name(catalog_name, namespace, table_name)
        try:
            if not spark.catalog.tableExists(full_name):
                raise SparkProcessingError(
                    f"Iceberg table '{full_name}' does not exist in catalog.",
                    code="iceberg_table_missing",
                    status_code=404,
                )
            df = spark.table(full_name)
            total = df.count()
            cols = list(df.columns)
            if "_lhx_processed_at" in cols and "_lhx_record_id" in cols:
                ordered = df.orderBy(F.col("_lhx_processed_at").asc(), F.col("_lhx_record_id").asc())
            elif cols:
                ordered = df.orderBy(F.col(f"`{cols[0].replace('`', '``')}`").asc())
            else:
                ordered = df
            collected = ordered.limit(offset + limit).collect()[offset:]
            return cols, [convert_spark_value(r) for r in collected], total
        except SparkProcessingError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed reading Iceberg preview for '%s': %s", full_name, exc.__class__.__name__)
            raise SparkProcessingError(
                "Failed to read preview records from Apache Iceberg table.",
                code="iceberg_preview_error",
                status_code=500,
            ) from exc
