"""Core Spark + Iceberg Bronze processing service."""

from dataclasses import dataclass
import logging
from pathlib import Path, PurePosixPath
import shutil
from typing import Any, Optional
import uuid

from app.bronze.bronze_reader import attach_bronze_metadata, read_source_dataframe
from app.bronze.bronze_writer import (
    BronzeWriteOutcome,
    read_bronze_table_preview,
    write_bronze_iceberg_table,
)
from app.bronze.processing_utils import build_bronze_table_name, build_workspace_namespace
from app.bronze.spark_session import SparkSessionManager, spark_session_manager
from app.core.config import Settings, get_settings
from app.services.storage_service import MinIOStorageService

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BronzeExecutionResult:
    """Combined read and Iceberg write statistics for one Bronze processing run."""

    records_read: int
    write_outcome: BronzeWriteOutcome
    column_rename_notes: dict[str, str]


class BronzeSparkService:
    """Executes PySpark Bronze reads from MinIO and writes to Iceberg Bronze tables."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        spark_manager: Optional[SparkSessionManager] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._spark_manager = spark_manager or spark_session_manager

    def process_raw_object_to_bronze(
        self,
        *,
        storage_service: MinIOStorageService,
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        ingestion_job_id: uuid.UUID,
        dataset_name: str,
        original_filename: str,
        file_format: str,
        content_checksum: str,
        source_bucket: str,
        source_object_key: str,
        namespace: Optional[str] = None,
        table_name: Optional[str] = None,
        schema_version: int = 1,
    ) -> BronzeExecutionResult:
        """
        Retrieve original object from MinIO, read via PySpark, attach Bronze metadata,
        write to Iceberg in lakehouse bucket, and verify read-back.
        """
        # Ensure target lakehouse bucket exists before Spark Iceberg writes
        storage_service.ensure_bucket_exists(self._settings.minio_bucket_lakehouse)

        staging_dir = Path(self._settings.spark_staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(original_filename).suffix.lower() or f".{file_format.lower()}"
        staged_filename = f"lhx_bronze_{uuid.uuid4().hex}{suffix}"
        temp_path = staging_dir / staged_filename

        try:
            stream = storage_service.get_object_stream(
                bucket_name=source_bucket,
                object_key=source_object_key,
            )
            try:
                with temp_path.open("wb") as staged_file:
                    shutil.copyfileobj(stream, staged_file)
            finally:
                if hasattr(stream, "close"):
                    stream.close()
                if hasattr(stream, "release_conn"):
                    stream.release_conn()

            spark = self._spark_manager.get_or_create()
            spark_input_path: Path | PurePosixPath = (
                PurePosixPath(self._settings.spark_container_staging_dir.rstrip("/")) / staged_filename
                if self._spark_manager.is_remote_mode
                else temp_path
            )
            df, rename_notes = read_source_dataframe(
                spark=spark,
                file_path=spark_input_path,
                file_format=file_format,
            )
            records_read = df.count()

            enriched_df = attach_bronze_metadata(
                df=df,
                dataset_id=dataset_id,
                workspace_id=workspace_id,
                ingestion_job_id=ingestion_job_id,
                source_file=original_filename,
                source_checksum=content_checksum,
                schema_version=schema_version,
            )

            target_ns = namespace or build_workspace_namespace(workspace_id)
            target_tbl = table_name or build_bronze_table_name(dataset_name, dataset_id)

            write_outcome = write_bronze_iceberg_table(
                spark=spark,
                df=enriched_df,
                catalog_name=self._settings.iceberg_catalog_name,
                namespace=target_ns,
                table_name=target_tbl,
                ingestion_job_id=ingestion_job_id,
            )

            return BronzeExecutionResult(
                records_read=records_read,
                write_outcome=write_outcome,
                column_rename_notes=rename_notes,
            )
        finally:
            temp_path.unlink(missing_ok=True)

    def preview_table(
        self,
        *,
        catalog_name: str,
        namespace: str,
        table_name: str,
        limit: int,
        offset: int = 0,
    ) -> tuple[list[str], list[dict[str, Any]], int]:
        """Read bounded preview rows from an existing Iceberg Bronze table."""
        spark = self._spark_manager.get_or_create()
        return read_bronze_table_preview(
            spark=spark,
            catalog_name=catalog_name,
            namespace=namespace,
            table_name=table_name,
            limit=limit,
            offset=offset,
        )
