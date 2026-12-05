"""Orchestration service managing Bronze Iceberg processing and metadata persistence."""

from datetime import datetime, timezone
import logging
import math
import re
from typing import Any, Optional
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.bronze.bronze_service import BronzeExecutionResult, BronzeSparkService
from app.bronze.iceberg_catalog import format_full_table_name
from app.bronze.processing_utils import build_bronze_table_name, build_workspace_namespace
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AppError,
    BronzeProcessingConflictError,
    DatabaseUnavailableError,
    FileValidationError,
    ResourceNotFoundError,
    SparkProcessingError,
    StorageUnavailableError,
)
from app.models.bronze_processing import BronzeProcessing
from app.models.bronze_table import BronzeTable
from app.models.dataset import Dataset
from app.models.ingestion_job import IngestionJob
from app.services.storage_service import MinIOStorageService

logger = logging.getLogger(__name__)

_SAFE_PG_SCHEMA_RE = re.compile(r"^[a-z_][a-z0-9_]*$")


def _sanitize_error_message(exc: Exception) -> str:
    """Return a concise, credential-free error string suitable for DB persistence."""
    message = str(exc).strip() or exc.__class__.__name__
    return message[:1000]


def _compute_duration_ms(started_at: datetime, completed_at: datetime) -> int:
    """Calculate non-negative elapsed milliseconds between two UTC timestamps."""
    start = started_at if started_at.tzinfo else started_at.replace(tzinfo=timezone.utc)
    end = completed_at if completed_at.tzinfo else completed_at.replace(tzinfo=timezone.utc)
    return max(0, int((end - start).total_seconds() * 1000))


class BronzeOrchestratorService:
    """Coordinates PostgreSQL Bronze metadata tracking with Spark Iceberg execution."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        spark_service: Optional[BronzeSparkService] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._spark_service = spark_service or BronzeSparkService(settings=self._settings)

    def _ensure_iceberg_jdbc_schema(self, db: Session) -> None:
        """Ensure PostgreSQL schema exists for Iceberg JdbcCatalog when applicable."""
        if self._settings.iceberg_catalog_type.lower() != "jdbc":
            return
        bind = db.get_bind()
        if bind is None or bind.dialect.name != "postgresql":
            return
        schema_name = self._settings.iceberg_jdbc_schema.strip()
        if not _SAFE_PG_SCHEMA_RE.match(schema_name):
            raise SparkProcessingError(
                "Configured Iceberg JDBC schema name is invalid.",
                code="invalid_iceberg_config",
                status_code=500,
            )
        db.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema_name}"))
        db.commit()

    def _resolve_target_ingestion_job(
        self,
        *,
        db: Session,
        dataset: Dataset,
        ingestion_job_id: Optional[uuid.UUID],
    ) -> IngestionJob:
        """Fetch and validate the ingestion job backing a Bronze processing request."""
        if ingestion_job_id is not None:
            job = db.scalar(
                select(IngestionJob).where(
                    IngestionJob.id == ingestion_job_id,
                    IngestionJob.dataset_id == dataset.id,
                )
            )
        else:
            job = db.scalar(
                select(IngestionJob)
                .where(IngestionJob.dataset_id == dataset.id)
                .order_by(IngestionJob.created_at.desc())
            )

        if job is None:
            raise ResourceNotFoundError(
                f"No ingestion job found for dataset '{dataset.id}'.",
                code="ingestion_job_not_found",
            )

        if job.status.upper() != "COMPLETED":
            raise FileValidationError(
                f"Ingestion job '{job.id}' has status '{job.status}' and cannot be processed into Bronze.",
                code="ingestion_job_not_completed",
            )
        return job

    def process_dataset(
        self,
        *,
        db: Session,
        storage_service: MinIOStorageService,
        dataset_id: uuid.UUID,
        ingestion_job_id: Optional[uuid.UUID] = None,
        reprocess: bool = False,
    ) -> tuple[BronzeProcessing, Optional[BronzeTable], bool]:
        """
        Execute or return an idempotent Bronze Iceberg processing run for a dataset.

        Returns (processing_run, bronze_table, idempotent_hit).
        """
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            raise ResourceNotFoundError(
                f"Dataset '{dataset_id}' was not found.",
                code="dataset_not_found",
            )

        job = self._resolve_target_ingestion_job(
            db=db,
            dataset=dataset,
            ingestion_job_id=ingestion_job_id,
        )

        existing_runs = list(
            db.scalars(
                select(BronzeProcessing)
                .where(
                    BronzeProcessing.workspace_id == dataset.workspace_id,
                    BronzeProcessing.dataset_id == dataset.id,
                    BronzeProcessing.ingestion_job_id == job.id,
                )
                .order_by(BronzeProcessing.created_at.desc())
            ).all()
        )

        for existing in existing_runs:
            if existing.status in {"PENDING", "RUNNING"}:
                raise BronzeProcessingConflictError(
                    f"Bronze processing for dataset '{dataset.id}' and job '{job.id}' is already {existing.status}."
                )

        latest_completed = next(
            (run for run in existing_runs if run.status == "COMPLETED"),
            None,
        )
        if latest_completed is not None and not reprocess:
            existing_table = (
                db.get(BronzeTable, latest_completed.bronze_table_id)
                if latest_completed.bronze_table_id is not None
                else db.scalar(
                    select(BronzeTable).where(
                        BronzeTable.workspace_id == dataset.workspace_id,
                        BronzeTable.dataset_id == dataset.id,
                    )
                )
            )
            return latest_completed, existing_table, True

        latest_run = existing_runs[0] if existing_runs else None
        if latest_run is not None and latest_run.status == "FAILED":
            retry_count = latest_run.retry_count + 1
        elif latest_run is not None:
            retry_count = latest_run.retry_count
        else:
            retry_count = 0

        existing_bronze_table = db.scalar(
            select(BronzeTable).where(
                BronzeTable.workspace_id == dataset.workspace_id,
                BronzeTable.dataset_id == dataset.id,
            )
        )

        self._ensure_iceberg_jdbc_schema(db)

        target_namespace = (
            existing_bronze_table.namespace
            if existing_bronze_table is not None
            else build_workspace_namespace(dataset.workspace_id)
        )
        target_table_name = (
            existing_bronze_table.table_name
            if existing_bronze_table is not None
            else build_bronze_table_name(dataset.name, dataset.id)
        )

        processing = BronzeProcessing(
            workspace_id=dataset.workspace_id,
            dataset_id=dataset.id,
            ingestion_job_id=job.id,
            bronze_table_id=existing_bronze_table.id if existing_bronze_table else None,
            status="PENDING",
            is_reprocess=reprocess,
            retry_count=retry_count,
        )
        db.add(processing)
        db.commit()
        db.refresh(processing)

        started_at = datetime.now(timezone.utc)
        processing.status = "RUNNING"
        processing.started_at = started_at
        db.commit()

        try:
            execution_result = self._execute_spark_and_persist(
                db=db,
                storage_service=storage_service,
                dataset=dataset,
                job=job,
                processing=processing,
                existing_bronze_table=existing_bronze_table,
                target_namespace=target_namespace,
                target_table_name=target_table_name,
                started_at=started_at,
            )
            return execution_result
        except Exception as exc:
            self._mark_processing_failed(
                db=db,
                processing_id=processing.id,
                started_at=started_at,
                exc=exc,
            )
            if isinstance(exc, StorageUnavailableError) and getattr(exc.__cause__, "code", None) in {
                "NoSuchKey",
                "NoSuchBucket",
            }:
                raise ResourceNotFoundError(
                    f"Raw source object '{dataset.storage_object_key}' was not found in object storage.",
                    code="raw_object_missing",
                ) from exc
            if isinstance(exc, AppError):
                raise
            if isinstance(exc, SQLAlchemyError):
                raise DatabaseUnavailableError(
                    "Failed to persist Bronze metadata in database.",
                ) from exc
            raise SparkProcessingError(
                "Bronze processing failed unexpectedly.",
                status_code=500,
            ) from exc

    def _execute_spark_and_persist(
        self,
        *,
        db: Session,
        storage_service: MinIOStorageService,
        dataset: Dataset,
        job: IngestionJob,
        processing: BronzeProcessing,
        existing_bronze_table: Optional[BronzeTable],
        target_namespace: str,
        target_table_name: str,
        started_at: datetime,
    ) -> tuple[BronzeProcessing, BronzeTable, bool]:
        """Run Spark Iceberg write and atomically update PostgreSQL Bronze metadata."""
        result: BronzeExecutionResult = self._spark_service.process_raw_object_to_bronze(
            storage_service=storage_service,
            workspace_id=dataset.workspace_id,
            dataset_id=dataset.id,
            ingestion_job_id=job.id,
            dataset_name=dataset.name,
            original_filename=dataset.original_filename,
            file_format=dataset.file_format,
            content_checksum=dataset.content_checksum,
            source_bucket=dataset.storage_bucket,
            source_object_key=dataset.storage_object_key,
            namespace=target_namespace,
            table_name=target_table_name,
            schema_version=1,
        )

        outcome = result.write_outcome
        bronze_table = existing_bronze_table
        if bronze_table is None:
            bronze_table = BronzeTable(
                workspace_id=dataset.workspace_id,
                dataset_id=dataset.id,
                table_name=outcome.table_name,
                namespace=outcome.namespace,
                catalog_name=outcome.catalog_name,
                warehouse_location=self._settings.iceberg_warehouse_uri,
                iceberg_format_version=outcome.iceberg_format_version,
                current_snapshot_id=outcome.current_snapshot_id,
                schema_json=outcome.schema_json,
                record_count=outcome.total_table_records,
            )
            db.add(bronze_table)
            db.flush()
        else:
            bronze_table.catalog_name = outcome.catalog_name
            bronze_table.warehouse_location = self._settings.iceberg_warehouse_uri
            bronze_table.iceberg_format_version = outcome.iceberg_format_version
            bronze_table.current_snapshot_id = outcome.current_snapshot_id
            bronze_table.schema_json = outcome.schema_json
            bronze_table.record_count = outcome.total_table_records

        completed_at = datetime.now(timezone.utc)
        processing.bronze_table_id = bronze_table.id
        processing.status = "COMPLETED"
        processing.records_read = result.records_read
        processing.records_written = outcome.records_written
        processing.snapshot_id = outcome.current_snapshot_id
        processing.completed_at = completed_at
        processing.duration_ms = _compute_duration_ms(started_at, completed_at)
        processing.error_message = None

        db.commit()
        db.refresh(bronze_table)
        db.refresh(processing)
        return processing, bronze_table, False

    def _mark_processing_failed(
        self,
        *,
        db: Session,
        processing_id: uuid.UUID,
        started_at: datetime,
        exc: Exception,
    ) -> None:
        """Persist FAILED status after rolling back any failed DB work."""
        try:
            db.rollback()
            run = db.get(BronzeProcessing, processing_id)
            if run is None:
                return
            completed_at = datetime.now(timezone.utc)
            run.status = "FAILED"
            run.completed_at = completed_at
            run.duration_ms = _compute_duration_ms(started_at, completed_at)
            run.error_message = _sanitize_error_message(exc)
            db.commit()
        except Exception as cleanup_exc:  # noqa: BLE001
            logger.warning(
                "Unable to record FAILED state for Bronze processing '%s': %s",
                processing_id,
                cleanup_exc.__class__.__name__,
            )

    def list_bronze_tables(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        search: Optional[str] = None,
    ) -> tuple[list[BronzeTable], int, int]:
        """Return paginated Iceberg Bronze tables with optional workspace/search filters."""
        filters = []
        if workspace_id is not None:
            filters.append(BronzeTable.workspace_id == workspace_id)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            filters.append(BronzeTable.table_name.ilike(pattern))

        count_stmt = select(func.count()).select_from(BronzeTable)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(BronzeTable)
            .where(*filters)
            .order_by(BronzeTable.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_bronze_table(self, *, db: Session, table_id: uuid.UUID) -> BronzeTable:
        """Return BronzeTable metadata or raise 404."""
        table = db.get(BronzeTable, table_id)
        if table is None:
            raise ResourceNotFoundError(
                f"Bronze table '{table_id}' was not found.",
                code="bronze_table_not_found",
            )
        return table

    def preview_bronze_table(
        self,
        *,
        db: Session,
        table_id: uuid.UUID,
        limit: int,
        offset: int = 0,
    ) -> tuple[BronzeTable, str, list[str], list[dict[str, Any]], int]:
        """Read bounded preview rows from the real Iceberg Bronze table."""
        table = self.get_bronze_table(db=db, table_id=table_id)
        columns, records, total_rows = self._spark_service.preview_table(
            catalog_name=table.catalog_name,
            namespace=table.namespace,
            table_name=table.table_name,
            limit=limit,
            offset=offset,
        )
        full_name = format_full_table_name(table.catalog_name, table.namespace, table.table_name)
        return table, full_name, columns, records, total_rows

    def list_processing_runs(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        dataset_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
    ) -> tuple[list[BronzeProcessing], int, int]:
        """Return paginated Bronze processing runs with optional filters."""
        filters = []
        if workspace_id is not None:
            filters.append(BronzeProcessing.workspace_id == workspace_id)
        if dataset_id is not None:
            filters.append(BronzeProcessing.dataset_id == dataset_id)
        if status and status.strip():
            filters.append(BronzeProcessing.status == status.strip().upper())

        count_stmt = select(func.count()).select_from(BronzeProcessing)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(BronzeProcessing)
            .where(*filters)
            .order_by(BronzeProcessing.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_processing_run(
        self,
        *,
        db: Session,
        processing_id: uuid.UUID,
    ) -> BronzeProcessing:
        """Return BronzeProcessing run metadata or raise 404."""
        run = db.get(BronzeProcessing, processing_id)
        if run is None:
            raise ResourceNotFoundError(
                f"Bronze processing run '{processing_id}' was not found.",
                code="bronze_processing_not_found",
            )
        return run


bronze_orchestrator_service = BronzeOrchestratorService()
