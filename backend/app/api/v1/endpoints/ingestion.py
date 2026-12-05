"""Ingestion upload and job tracking HTTP endpoints."""

from typing import Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import PaginationMeta
from app.schemas.dataset import DatasetDetailResponse
from app.schemas.ingestion import (
    IngestionJobListResponse,
    IngestionJobResponse,
    IngestionUploadResponse,
)
from app.services.ingestion_service import ingestion_service
from app.services.storage_service import MinIOStorageService

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])


def get_storage_service(settings: Settings = Depends(get_settings)) -> MinIOStorageService:
    """Dependency providing a configured MinIO storage service."""
    return MinIOStorageService(settings=settings)


@router.post(
    "/upload",
    response_model=IngestionUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and ingest a CSV, JSON, or NDJSON file",
)
async def upload_file(
    file: UploadFile = File(..., description="CSV, JSON, or NDJSON dataset file"),
    workspace_id: Optional[uuid.UUID] = Form(default=None),
    source_name: Optional[str] = Form(default=None, max_length=150),
    dataset_name: Optional[str] = Form(default=None, max_length=180),
    description: Optional[str] = Form(default=None, max_length=1000),
    db: Session = Depends(get_db),
    storage_service: MinIOStorageService = Depends(get_storage_service),
    settings: Settings = Depends(get_settings),
) -> IngestionUploadResponse:
    """Validate an uploaded file, infer its schema, store in MinIO, and persist metadata."""
    dataset, job = await ingestion_service.upload_and_ingest(
        db=db,
        storage_service=storage_service,
        settings=settings,
        upload_file=file,
        workspace_id=workspace_id,
        source_name=source_name,
        dataset_name=dataset_name,
        description=description,
    )
    return IngestionUploadResponse(
        message="File ingested and stored successfully.",
        dataset=DatasetDetailResponse.model_validate(dataset),
        ingestion_job=IngestionJobResponse.model_validate(job),
    )


@router.get(
    "/jobs",
    response_model=IngestionJobListResponse,
    status_code=status.HTTP_200_OK,
    summary="List ingestion jobs",
)
def list_ingestion_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    db: Session = Depends(get_db),
) -> IngestionJobListResponse:
    """Return paginated ingestion jobs with optional status and workspace filters."""
    items, total, total_pages = ingestion_service.list_jobs(
        db=db,
        page=page,
        page_size=page_size,
        status_filter=status_filter,
        workspace_id=workspace_id,
    )
    return IngestionJobListResponse(
        items=[IngestionJobResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/jobs/{job_id}",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_200_OK,
    summary="Get ingestion job details",
)
def get_ingestion_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> IngestionJobResponse:
    """Return details for a specific ingestion job."""
    job = ingestion_service.get_job(db=db, job_id=job_id)
    return IngestionJobResponse.model_validate(job)
