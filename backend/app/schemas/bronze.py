"""Pydantic schemas for Bronze Iceberg tables, processing runs, and previews."""

from datetime import datetime
from typing import Any, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import PaginationMeta


class BronzeProcessRequest(BaseModel):
    """Optional request payload for triggering Bronze Iceberg processing."""

    ingestion_job_id: Optional[uuid.UUID] = None
    reprocess: bool = False


class BronzeTableSummaryResponse(BaseModel):
    """Summary metadata for a registered Apache Iceberg Bronze table."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    dataset_id: uuid.UUID
    table_name: str
    namespace: str
    catalog_name: str
    warehouse_location: str
    iceberg_format_version: int
    current_snapshot_id: Optional[str]
    record_count: int
    created_at: datetime
    updated_at: datetime


class BronzeTableDetailResponse(BronzeTableSummaryResponse):
    """Detailed Bronze Iceberg table metadata including Spark/Iceberg schema."""

    schema_definition: dict[str, Any] = Field(
        validation_alias="schema_json",
        serialization_alias="schema_json",
    )


class BronzeTableListResponse(BaseModel):
    """Paginated list of Bronze Iceberg tables."""

    items: list[BronzeTableSummaryResponse]
    pagination: PaginationMeta


class BronzeProcessingSummaryResponse(BaseModel):
    """Execution summary for a single Bronze processing run."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    dataset_id: uuid.UUID
    ingestion_job_id: uuid.UUID
    bronze_table_id: Optional[uuid.UUID]
    status: str
    records_read: int
    records_written: int
    snapshot_id: Optional[str]
    is_reprocess: bool
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_ms: Optional[int]
    error_message: Optional[str]
    retry_count: int
    created_at: datetime


class BronzeProcessingListResponse(BaseModel):
    """Paginated list of Bronze processing runs."""

    items: list[BronzeProcessingSummaryResponse]
    pagination: PaginationMeta


class BronzeProcessResponse(BaseModel):
    """Response returned by POST /api/v1/bronze/process/{dataset_id}."""

    processing: BronzeProcessingSummaryResponse
    bronze_table: Optional[BronzeTableDetailResponse] = None
    idempotent_hit: bool = False
    message: str


class BronzeTablePreviewResponse(BaseModel):
    """Bounded record preview read directly from an Iceberg Bronze table."""

    table_id: uuid.UUID
    full_table_name: str
    current_snapshot_id: Optional[str]
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    total_rows: int = Field(ge=0)
    returned_rows: int = Field(ge=0)
    columns: list[str]
    records: list[dict[str, Any]]
