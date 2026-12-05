"""Dataset explorer and preview HTTP endpoints."""

from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.ingestion import get_storage_service
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import PaginationMeta
from app.schemas.dataset import (
    DatasetDetailResponse,
    DatasetListResponse,
    DatasetPreviewResponse,
    DatasetSummaryResponse,
)
from app.services.dataset_service import dataset_service
from app.services.storage_service import MinIOStorageService

router = APIRouter(prefix="/datasets", tags=["Datasets"])


@router.get(
    "",
    response_model=DatasetListResponse,
    status_code=status.HTTP_200_OK,
    summary="List registered datasets",
)
def list_datasets(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    file_format: Optional[str] = Query(default=None),
    storage_layer: Optional[str] = Query(default=None),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
) -> DatasetListResponse:
    """Return paginated datasets with optional filtering."""
    items, total, total_pages = dataset_service.list_datasets(
        db=db,
        page=page,
        page_size=page_size,
        file_format=file_format,
        storage_layer=storage_layer,
        workspace_id=workspace_id,
        search=search,
    )
    return DatasetListResponse(
        items=[DatasetSummaryResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/{dataset_id}",
    response_model=DatasetDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get dataset metadata and detected schema",
)
def get_dataset(
    dataset_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> DatasetDetailResponse:
    """Return full metadata and detected schema for a dataset."""
    dataset = dataset_service.get_dataset(db=db, dataset_id=dataset_id)
    return DatasetDetailResponse.model_validate(dataset)


@router.get(
    "/{dataset_id}/preview",
    response_model=DatasetPreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Preview bounded records from stored dataset file",
)
def preview_dataset(
    dataset_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    storage_service: MinIOStorageService = Depends(get_storage_service),
    settings: Settings = Depends(get_settings),
) -> DatasetPreviewResponse:
    """Return a bounded preview of actual records stored in MinIO."""
    effective_limit = min(limit, settings.preview_max_rows)
    dataset, columns, records = dataset_service.preview_dataset(
        db=db,
        storage_service=storage_service,
        dataset_id=dataset_id,
        limit=effective_limit,
    )
    return DatasetPreviewResponse(
        dataset_id=dataset.id,
        dataset_name=dataset.name,
        file_format=dataset.file_format,
        limit=effective_limit,
        returned_rows=len(records),
        columns=columns,
        records=records,
    )
