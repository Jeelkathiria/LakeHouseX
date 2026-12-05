"""Pydantic schemas for datasets and schema profiles."""

from datetime import datetime
from typing import Any, Optional
import uuid

from pydantic import BaseModel, ConfigDict

from app.schemas.common import PaginationMeta


class ColumnProfileSchema(BaseModel):
    """Inferred profile for a single column."""

    name: str
    inferred_type: str
    total_records: int
    null_count: int
    non_null_count: int
    null_percentage: float
    sample_values: list[Any]


class SchemaMetadataSchema(BaseModel):
    """Detected dataset schema metadata."""

    file_format: str
    total_records: int
    column_count: int
    columns: list[ColumnProfileSchema]
    duplicate_columns: list[str]
    schema_consistent: bool
    warnings: list[str]


class DatasetSummaryResponse(BaseModel):
    """Summary representation of a registered dataset."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    source_id: Optional[uuid.UUID]
    name: str
    original_filename: str
    description: Optional[str]
    file_format: str
    file_size_bytes: int
    storage_layer: str
    record_count: int
    storage_bucket: str
    storage_object_key: str
    storage_location: str
    upload_status: str
    content_checksum: str
    created_at: datetime
    updated_at: datetime


class DatasetDetailResponse(DatasetSummaryResponse):
    """Detailed dataset metadata including detected schema."""

    schema_metadata: dict[str, Any]


class DatasetListResponse(BaseModel):
    """Paginated list of datasets."""

    items: list[DatasetSummaryResponse]
    pagination: PaginationMeta


class DatasetPreviewResponse(BaseModel):
    """Bounded preview of actual stored dataset records."""

    dataset_id: uuid.UUID
    dataset_name: str
    file_format: str
    limit: int
    returned_rows: int
    columns: list[str]
    records: list[dict[str, Any]]
