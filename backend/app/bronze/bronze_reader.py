"""Spark DataFrame readers and technical Bronze metadata attachment."""

from pathlib import Path, PurePosixPath
from typing import Any, Union
import uuid

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from app.bronze.processing_utils import resolve_source_column_names
from app.core.exceptions import SparkProcessingError


def _strip_bom_header(df: DataFrame) -> DataFrame:
    """Strip UTF-8 BOM prefix if present on the first CSV column name."""
    cols = df.columns
    if cols and cols[0].startswith("\ufeff"):
        cleaned = [cols[0].lstrip("\ufeff"), *cols[1:]]
        return df.toDF(*cleaned)
    return df


def _check_corrupt_json_records(df: DataFrame, file_format: str) -> DataFrame:
    """Fail cleanly if Spark detected corrupt JSON/NDJSON records rather than dropping them."""
    if "_lhx_corrupt_record" in df.columns:
        corrupt_count = df.filter(F.col("_lhx_corrupt_record").isNotNull()).count()
        if corrupt_count > 0:
            raise SparkProcessingError(
                f"Detected {corrupt_count} malformed {file_format.upper()} record(s) during Bronze read.",
                code="malformed_source_records",
                status_code=422,
            )
        return df.drop("_lhx_corrupt_record")
    return df


def read_source_dataframe(
    *,
    spark: SparkSession,
    file_path: Union[Path, PurePosixPath, str],
    file_format: str,
) -> tuple[DataFrame, dict[str, str]]:
    """
    Read an original CSV, JSON, or NDJSON file into a Spark DataFrame
    while preserving source fidelity and avoiding column collisions.
    """
    fmt = file_format.lower()
    path_str = str(file_path)

    if fmt == "csv":
        df = (
            spark.read.option("header", "true")
            .option("encoding", "UTF-8")
            .option("quote", '"')
            .option("escape", '"')
            .option("multiLine", "true")
            .option("inferSchema", "false")
            .option("nullValue", "")
            .option("mode", "FAILFAST")
            .csv(path_str)
        )
        df = _strip_bom_header(df)
    elif fmt == "json":
        df = (
            spark.read.option("multiLine", "true")
            .option("encoding", "UTF-8")
            .option("mode", "PERMISSIVE")
            .option("columnNameOfCorruptRecord", "_lhx_corrupt_record")
            .json(path_str)
        )
        df = _check_corrupt_json_records(df, "json")
    elif fmt == "ndjson":
        df = (
            spark.read.option("multiLine", "false")
            .option("encoding", "UTF-8")
            .option("mode", "PERMISSIVE")
            .option("columnNameOfCorruptRecord", "_lhx_corrupt_record")
            .json(path_str)
        )
        df = _check_corrupt_json_records(df, "ndjson")
    else:
        raise SparkProcessingError(
            f"Unsupported source format '{file_format}' for Bronze processing.",
            code="unsupported_bronze_format",
            status_code=422,
        )

    if not df.columns:
        raise SparkProcessingError(
            "Source file produced zero columns when read by Spark.",
            code="empty_source_schema",
            status_code=422,
        )

    resolved_cols, rename_notes = resolve_source_column_names(df.columns)
    if resolved_cols != df.columns:
        df = df.toDF(*resolved_cols)

    return df, rename_notes


def attach_bronze_metadata(
    *,
    df: DataFrame,
    dataset_id: uuid.UUID,
    workspace_id: uuid.UUID,
    ingestion_job_id: uuid.UUID,
    source_file: str,
    source_checksum: str,
    schema_version: int = 1,
) -> DataFrame:
    """Attach standard `_lhx_*` technical metadata columns without altering business columns."""
    return (
        df.withColumn("_lhx_record_id", F.expr("uuid()"))
        .withColumn("_lhx_dataset_id", F.lit(str(dataset_id)))
        .withColumn("_lhx_workspace_id", F.lit(str(workspace_id)))
        .withColumn("_lhx_ingestion_job_id", F.lit(str(ingestion_job_id)))
        .withColumn("_lhx_ingested_at", F.current_timestamp())
        .withColumn("_lhx_source_file", F.lit(source_file))
        .withColumn("_lhx_source_checksum", F.lit(source_checksum))
        .withColumn("_lhx_schema_version", F.lit(schema_version))
    )


def convert_spark_value(value: Any) -> Any:
    """Recursively convert Spark Row / datetime / Decimal values to JSON-safe Python types."""
    if value is None:
        return None
    if hasattr(value, "asDict"):
        return {k: convert_spark_value(v) for k, v in value.asDict(recursive=False).items()}
    if isinstance(value, list):
        return [convert_spark_value(v) for v in value]
    if isinstance(value, dict):
        return {k: convert_spark_value(v) for k, v in value.items()}
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (int, float, bool, str)):
        return value
    return str(value)
