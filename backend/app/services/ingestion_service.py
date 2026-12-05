"""Ingestion orchestration service coordinating validation, schema detection, MinIO, and PostgreSQL."""

from datetime import datetime, timezone
import logging
import math
from pathlib import Path
from typing import Optional
import uuid

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import (
    AppError,
    DuplicateDatasetError,
    ResourceNotFoundError,
)
from app.models.data_source import DataSource
from app.models.dataset import Dataset
from app.models.ingestion_job import IngestionJob
from app.models.workspace import Workspace
from app.services.file_validator import stream_upload_to_tempfile
from app.services.schema_detector import analyze_file
from app.services.storage_service import MinIOStorageService

logger = logging.getLogger(__name__)


class IngestionService:
    """Business logic for file ingestion, duplicate protection, and job queries."""

    def _resolve_workspace(self, db: Session, workspace_id: Optional[uuid.UUID]) -> Workspace:
        if workspace_id is not None:
            workspace = db.get(Workspace, workspace_id)
            if workspace is None:
                raise ResourceNotFoundError(
                    f"Workspace '{workspace_id}' was not found.",
                    code="workspace_not_found",
                )
            return workspace

        stmt = select(Workspace).where(Workspace.name == "Default Workspace")
        workspace = db.scalar(stmt)
        if workspace is None:
            workspace = Workspace(
                name="Default Workspace",
                description="Default workspace created for LakeHouseX ingestion.",
            )
            db.add(workspace)
            db.flush()
        return workspace

    def _resolve_data_source(
        self,
        *,
        db: Session,
        workspace_id: uuid.UUID,
        source_name: str,
        file_format: str,
    ) -> DataSource:
        stmt = select(DataSource).where(
            DataSource.workspace_id == workspace_id,
            DataSource.name == source_name,
        )
        source = db.scalar(stmt)
        if source is None:
            source = DataSource(
                workspace_id=workspace_id,
                name=source_name,
                source_type=file_format,
                connection_status="connected",
                configuration={"ingestion_mode": "file_upload"},
            )
            db.add(source)
            db.flush()
        return source

    def _resolve_dataset_name(
        self,
        *,
        db: Session,
        workspace_id: uuid.UUID,
        storage_layer: str,
        requested_name: Optional[str],
        safe_filename: str,
        checksum: str,
    ) -> str:
        if requested_name and requested_name.strip():
            candidate = requested_name.strip()[:180]
            existing = db.scalar(
                select(Dataset).where(
                    Dataset.workspace_id == workspace_id,
                    Dataset.storage_layer == storage_layer,
                    Dataset.name == candidate,
                )
            )
            if existing is not None:
                raise AppError(
                    f"Dataset '{candidate}' already exists in layer '{storage_layer}'.",
                    code="dataset_name_conflict",
                    status_code=409,
                )
            return candidate

        base_stem = (Path(safe_filename).stem or "dataset")[:160]
        existing = db.scalar(
            select(Dataset).where(
                Dataset.workspace_id == workspace_id,
                Dataset.storage_layer == storage_layer,
                Dataset.name == base_stem,
            )
        )
        if existing is None:
            return base_stem
        return f"{base_stem}_{checksum[:8]}"

    @staticmethod
    def _build_duplicate_error(existing: Dataset) -> DuplicateDatasetError:
        return DuplicateDatasetError(
            "Identical file content has already been ingested in this workspace.",
            details={
                "existing_dataset_id": str(existing.id),
                "existing_dataset_name": existing.name,
                "content_checksum": existing.content_checksum,
                "storage_location": existing.storage_location,
            },
        )

    async def upload_and_ingest(
        self,
        *,
        db: Session,
        storage_service: MinIOStorageService,
        settings: Settings,
        upload_file: UploadFile,
        workspace_id: Optional[uuid.UUID] = None,
        source_name: Optional[str] = None,
        dataset_name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> tuple[Dataset, IngestionJob]:
        """Validate, profile, store in MinIO, and persist ingestion metadata atomically."""
        started_at = datetime.now(timezone.utc)
        validated = await stream_upload_to_tempfile(
            upload_file=upload_file,
            max_size_bytes=settings.max_upload_size_bytes,
            chunk_size_bytes=settings.upload_chunk_size_bytes,
        )

        uploaded_to_minio = False
        bucket_name = settings.minio_bucket_raw
        object_key = ""

        try:
            workspace = self._resolve_workspace(db, workspace_id)

            # Fast pre-check for duplicate content in workspace
            duplicate = db.scalar(
                select(Dataset).where(
                    Dataset.workspace_id == workspace.id,
                    Dataset.content_checksum == validated.content_checksum,
                )
            )
            if duplicate is not None:
                raise self._build_duplicate_error(duplicate)

            # Validate actual file content and infer schema
            schema_result = analyze_file(
                file_path=validated.temp_path,
                file_format=validated.file_format,
                max_sample_values=settings.schema_sample_limit,
            )

            dataset_id = uuid.uuid4()
            object_key = storage_service.build_object_key(
                workspace_id=workspace.id,
                dataset_id=dataset_id,
                filename=validated.safe_filename,
            )

            effective_source_name = (
                source_name.strip()
                if source_name and source_name.strip()
                else f"Upload: {validated.safe_filename}"
            )[:150]
            data_source = self._resolve_data_source(
                db=db,
                workspace_id=workspace.id,
                source_name=effective_source_name,
                file_format=validated.file_format,
            )

            storage_layer = "raw"
            resolved_dataset_name = self._resolve_dataset_name(
                db=db,
                workspace_id=workspace.id,
                storage_layer=storage_layer,
                requested_name=dataset_name,
                safe_filename=validated.safe_filename,
                checksum=validated.content_checksum,
            )

            # Upload original file untouched to MinIO
            storage_service.upload_file(
                bucket_name=bucket_name,
                object_key=object_key,
                file_path=validated.temp_path,
                content_type=validated.content_type,
            )
            uploaded_to_minio = True

            completed_at = datetime.now(timezone.utc)
            dataset = Dataset(
                id=dataset_id,
                workspace_id=workspace.id,
                source_id=data_source.id,
                name=resolved_dataset_name,
                original_filename=validated.original_filename,
                description=description.strip() if description else None,
                file_format=validated.file_format,
                file_size_bytes=validated.file_size_bytes,
                storage_layer=storage_layer,
                record_count=schema_result.total_records,
                schema_metadata=schema_result.to_metadata_dict(),
                storage_bucket=bucket_name,
                storage_object_key=object_key,
                storage_location=f"s3://{bucket_name}/{object_key}",
                upload_status="completed",
                content_checksum=validated.content_checksum,
            )
            ingestion_job = IngestionJob(
                workspace_id=workspace.id,
                source_id=data_source.id,
                dataset_id=dataset.id,
                status="completed",
                original_filename=validated.original_filename,
                file_format=validated.file_format,
                file_size_bytes=validated.file_size_bytes,
                content_checksum=validated.content_checksum,
                records_processed=schema_result.total_records,
                error_message=None,
                started_at=started_at,
                completed_at=completed_at,
            )

            db.add(dataset)
            db.add(ingestion_job)
            db.commit()
            db.refresh(dataset)
            db.refresh(ingestion_job)

            logger.info(
                "Ingested dataset '%s' (%s) with %s records",
                dataset.name,
                dataset.id,
                dataset.record_count,
            )
            return dataset, ingestion_job

        except IntegrityError as exc:
            db.rollback()
            if uploaded_to_minio and object_key:
                storage_service.delete_object(bucket_name=bucket_name, object_key=object_key)

            # Handle concurrent duplicate upload race cleanly
            existing = db.scalar(
                select(Dataset).where(
                    Dataset.content_checksum == validated.content_checksum
                )
            )
            if existing is not None:
                raise self._build_duplicate_error(existing) from exc
            raise

        except SQLAlchemyError:
            db.rollback()
            if uploaded_to_minio and object_key:
                storage_service.delete_object(bucket_name=bucket_name, object_key=object_key)
            raise

        except Exception:
            db.rollback()
            if uploaded_to_minio and object_key:
                storage_service.delete_object(bucket_name=bucket_name, object_key=object_key)
            raise

        finally:
            validated.temp_path.unlink(missing_ok=True)

    def list_jobs(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        status_filter: Optional[str] = None,
        workspace_id: Optional[uuid.UUID] = None,
    ) -> tuple[list[IngestionJob], int, int]:
        """Return paginated ingestion jobs with optional status and workspace filters."""
        filters = []
        if status_filter:
            filters.append(IngestionJob.status == status_filter.strip().lower())
        if workspace_id:
            filters.append(IngestionJob.workspace_id == workspace_id)

        count_stmt = select(func.count()).select_from(IngestionJob)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(IngestionJob)
            .where(*filters)
            .order_by(IngestionJob.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_job(self, *, db: Session, job_id: uuid.UUID) -> IngestionJob:
        """Retrieve a single ingestion job or raise 404."""
        job = db.get(IngestionJob, job_id)
        if job is None:
            raise ResourceNotFoundError(
                f"Ingestion job '{job_id}' was not found.",
                code="ingestion_job_not_found",
            )
        return job


ingestion_service = IngestionService()
