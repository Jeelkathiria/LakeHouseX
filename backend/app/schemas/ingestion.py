"""Pydantic schemas for ingestion jobs and file upload responses."""

from datetime import datetime
from typing import Optional
import uuid

from pydantic import BaseModel, ConfigDict

from app.schemas.common import PaginationMeta
from app.schemas.dataset import DatasetDetailResponse


class IngestionJobResponse(BaseModel):
    """Serialized ingestion job metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    source_id: uuid.UUID
    dataset_id: Optional[uuid.UUID]
    status: str
    original_filename: Optional[str]
    file_format: Optional[str]
    file_size_bytes: int
    content_checksum: Optional[str]
    records_processed: int
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime


class IngestionJobListResponse(BaseModel):
    """Paginated list of ingestion jobs."""

    items: list[IngestionJobResponse]
    pagination: PaginationMeta


class IngestionUploadResponse(BaseModel):
    """Response returned after successful file upload, storage, and metadata persistence."""

    message: str
    dataset: DatasetDetailResponse
    ingestion_job: IngestionJobResponse
