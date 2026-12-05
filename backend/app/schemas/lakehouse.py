"""Pydantic schemas for Phase 5 Silver tables, Gold transformations, and Gold tables."""

from datetime import datetime
from typing import Any, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import PaginationMeta
from app.schemas.transformation import InlineTransformationRuleSchema, TransformationRunDetailResponse


class SilverProcessRequest(BaseModel):
    """Trigger payload for POST /api/v1/silver/process/{dataset_id}."""

    rules: Optional[list[InlineTransformationRuleSchema]] = None
    schema_targets: dict[str, Any] = Field(default_factory=dict)
    expected_columns: Optional[list[str]] = None
    strict_columns: bool = False
    duplicate_check_keys: Optional[list[str]] = None
    write_mode: str = "overwrite"
    reprocess: bool = False

    @field_validator("write_mode")
    @classmethod
    def validate_write_mode(cls, value: str) -> str:
        mode = value.strip().lower()
        if mode not in {"overwrite", "append"}:
            raise ValueError("write_mode must be 'overwrite' or 'append'")
        return mode


class SilverTableSummaryResponse(BaseModel):
    """Summary metadata for a Silver Apache Iceberg table."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    dataset_id: uuid.UUID
    bronze_table_id: uuid.UUID
    latest_transformation_run_id: Optional[uuid.UUID]
    table_name: str
    namespace: str
    catalog_name: str
    warehouse_location: str
    rejected_table_name: Optional[str]
    rejected_record_count: int
    iceberg_format_version: int
    current_snapshot_id: Optional[str]
    rejected_snapshot_id: Optional[str]
    record_count: int
    created_at: datetime
    updated_at: datetime


class SilverTableDetailResponse(SilverTableSummaryResponse):
    """Detailed Silver Iceberg table metadata including schema."""

    schema_definition: dict[str, Any] = Field(
        validation_alias="schema_json",
        serialization_alias="schema_json",
    )


class SilverTableListResponse(BaseModel):
    """Paginated list of Silver Iceberg tables."""

    items: list[SilverTableSummaryResponse]
    pagination: PaginationMeta


class SilverProcessResponse(BaseModel):
    """Response from promoting a Bronze dataset into Silver & Rejected Iceberg tables."""

    silver_table: SilverTableDetailResponse
    transformation_run: TransformationRunDetailResponse
    idempotent_hit: bool = False
    message: str


class IcebergTablePreviewResponse(BaseModel):
    """Bounded record preview from a Silver or Gold Iceberg table."""

    table_id: uuid.UUID
    full_table_name: str
    current_snapshot_id: Optional[str]
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    total_rows: int = Field(ge=0)
    returned_rows: int = Field(ge=0)
    columns: list[str]
    records: list[dict[str, Any]]


class GoldTransformationCreateRequest(BaseModel):
    """Create a reusable Gold analytical transformation configuration."""

    workspace_id: uuid.UUID
    name: str = Field(min_length=1, max_length=150)
    description: Optional[str] = None
    input_silver_table_ids: list[uuid.UUID] = Field(min_length=1)
    join_config: dict[str, Any] = Field(default_factory=dict)
    selected_columns: list[str] = Field(default_factory=list)
    grouping_columns: list[Any] = Field(default_factory=list)
    aggregations: list[dict[str, Any]] = Field(default_factory=list)
    derived_columns: list[dict[str, Any]] = Field(default_factory=list)
    filter_conditions: list[dict[str, Any]] = Field(default_factory=list)
    order_by: list[dict[str, Any]] = Field(default_factory=list)
    result_limit: Optional[int] = Field(default=None, ge=1, le=100000)
    output_table_name: str = Field(min_length=1, max_length=180)
    write_mode: str = "overwrite"
    enabled: bool = True

    @field_validator("write_mode")
    @classmethod
    def validate_write_mode(cls, value: str) -> str:
        mode = value.strip().lower()
        if mode not in {"overwrite", "append"}:
            raise ValueError("write_mode must be 'overwrite' or 'append'")
        return mode


class GoldTransformationResponse(BaseModel):
    """Persisted Gold transformation configuration response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    description: Optional[str]
    input_silver_table_ids: list[str]
    join_config: dict[str, Any]
    selected_columns: list[str]
    grouping_columns: list[Any]
    aggregations: list[dict[str, Any]]
    derived_columns: list[dict[str, Any]]
    filter_conditions: list[dict[str, Any]]
    order_by: list[dict[str, Any]]
    result_limit: Optional[int]
    output_table_name: str
    write_mode: str
    enabled: bool
    created_at: datetime
    updated_at: datetime


class GoldTransformationListResponse(BaseModel):
    """Paginated list of Gold transformation definitions."""

    items: list[GoldTransformationResponse]
    pagination: PaginationMeta


class GoldExecuteRequest(BaseModel):
    """Optional parameters when executing a Gold transformation."""

    reprocess: bool = False


class GoldTableSummaryResponse(BaseModel):
    """Summary metadata for a Gold Apache Iceberg table."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    gold_transformation_id: uuid.UUID
    table_name: str
    namespace: str
    catalog_name: str
    warehouse_location: str
    iceberg_format_version: int
    current_snapshot_id: Optional[str]
    record_count: int
    last_execution_key: Optional[str]
    last_executed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class GoldTableDetailResponse(GoldTableSummaryResponse):
    """Detailed Gold Iceberg table metadata including schema."""

    schema_definition: dict[str, Any] = Field(
        validation_alias="schema_json",
        serialization_alias="schema_json",
    )


class GoldTableListResponse(BaseModel):
    """Paginated list of Gold Iceberg tables."""

    items: list[GoldTableSummaryResponse]
    pagination: PaginationMeta


class GoldExecuteResponse(BaseModel):
    """Response from executing a Gold analytical transformation."""

    gold_table: GoldTableDetailResponse
    idempotent_hit: bool = False
    message: str
