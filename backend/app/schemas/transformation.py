"""Pydantic schemas for Phase 4 transformation rules, runs, metrics, and rejected records."""

from datetime import datetime
from typing import Any, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import PaginationMeta
from app.transformations.rule_types import SUPPORTED_RULE_TYPES, normalize_target_type


class InlineTransformationRuleSchema(BaseModel):
    """Rule definition accepted inline inside a transformation execution request."""

    rule_id: Optional[str] = None
    name: str = Field(min_length=1, max_length=150)
    column_name: Optional[str] = Field(default=None, max_length=180)
    transformation_type: str = Field(min_length=1, max_length=60)
    configuration: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    execution_order: int = 0

    @field_validator("transformation_type")
    @classmethod
    def validate_rule_type(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in SUPPORTED_RULE_TYPES:
            raise ValueError(
                f"Unsupported transformation_type '{value}'. Allowed: {sorted(SUPPORTED_RULE_TYPES)}"
            )
        return cleaned


class TransformationRuleCreateRequest(BaseModel):
    """Create a persistent transformation rule scoped to a workspace or dataset."""

    workspace_id: uuid.UUID
    dataset_id: Optional[uuid.UUID] = None
    name: str = Field(min_length=1, max_length=150)
    column_name: Optional[str] = Field(default=None, max_length=180)
    transformation_type: str = Field(min_length=1, max_length=60)
    configuration: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    execution_order: int = 0

    @field_validator("transformation_type")
    @classmethod
    def validate_rule_type(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in SUPPORTED_RULE_TYPES:
            raise ValueError(
                f"Unsupported transformation_type '{value}'. Allowed: {sorted(SUPPORTED_RULE_TYPES)}"
            )
        return cleaned


class TransformationRuleUpdateRequest(BaseModel):
    """Partial update payload for a persisted transformation rule."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    column_name: Optional[str] = Field(default=None, max_length=180)
    configuration: Optional[dict[str, Any]] = None
    enabled: Optional[bool] = None
    execution_order: Optional[int] = None


class TransformationRuleResponse(BaseModel):
    """Persisted transformation rule response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    dataset_id: Optional[uuid.UUID]
    name: str
    column_name: Optional[str]
    transformation_type: str
    configuration: dict[str, Any]
    enabled: bool
    execution_order: int
    created_at: datetime
    updated_at: datetime


class TransformationRuleListResponse(BaseModel):
    """Paginated list of transformation rules."""

    items: list[TransformationRuleResponse]
    pagination: PaginationMeta


class TransformationExecuteRequest(BaseModel):
    """Execution request for POST /api/v1/transformations/execute/{dataset_id}."""

    rules: Optional[list[InlineTransformationRuleSchema]] = None
    schema_targets: dict[str, Any] = Field(default_factory=dict)
    expected_columns: Optional[list[str]] = None
    strict_columns: bool = False
    duplicate_check_keys: Optional[list[str]] = None
    reprocess: bool = False

    @field_validator("schema_targets")
    @classmethod
    def validate_schema_targets(cls, value: dict[str, Any]) -> dict[str, Any]:
        for col_name, spec in value.items():
            raw_type = spec.get("target_type", "string") if isinstance(spec, dict) else str(spec)
            normalize_target_type(str(raw_type))
        return value


class TransformationMetricResponse(BaseModel):
    """Exact Spark-computed metrics for a transformation run."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transformation_run_id: uuid.UUID
    workspace_id: uuid.UUID
    dataset_id: uuid.UUID
    input_records: int
    processed_records: int
    rejected_records: int
    duplicates_detected: int
    duplicates_removed: int
    nulls_detected: int
    type_conversion_failures: int
    validation_failures: int
    warnings_count: int
    empty_rows_detected: int
    duration_ms: Optional[int]
    column_metrics: dict[str, Any]
    created_at: datetime


class TransformationRunSummaryResponse(BaseModel):
    """Summary metadata for a single transformation execution run."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    dataset_id: uuid.UUID
    bronze_table_id: uuid.UUID
    silver_table_id: Optional[uuid.UUID]
    source_snapshot_id: Optional[str]
    status: str
    execution_key: str
    is_retry: bool
    retry_count: int
    parent_run_id: Optional[uuid.UUID]
    staged_valid_table: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_ms: Optional[int]
    error_message: Optional[str]
    created_at: datetime


class TransformationRunDetailResponse(TransformationRunSummaryResponse):
    """Detailed transformation run including rule snapshot and metrics."""

    rules_snapshot: dict[str, Any]
    metric: Optional[TransformationMetricResponse] = None


class TransformationRunListResponse(BaseModel):
    """Paginated list of transformation runs."""

    items: list[TransformationRunSummaryResponse]
    pagination: PaginationMeta


class TransformationExecuteResponse(BaseModel):
    """Response from executing or retrying a transformation run."""

    run: TransformationRunDetailResponse
    idempotent_hit: bool = False
    message: str


class RejectedRecordResponse(BaseModel):
    """Quarantined record metadata preserving original payload and failure reason."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    dataset_id: uuid.UUID
    transformation_run_id: uuid.UUID
    bronze_record_id: Optional[str]
    failed_column: Optional[str]
    failed_rule: str
    rejection_reason: str
    original_record: dict[str, Any]
    rejected_at: datetime
    reprocessed: bool


class RejectedRecordListResponse(BaseModel):
    """Paginated list of rejected records."""

    items: list[RejectedRecordResponse]
    pagination: PaginationMeta


class TransformationPreviewResponse(BaseModel):
    """Bounded preview of transformed valid records."""

    run_id: uuid.UUID
    staged_table_name: str
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    total_rows: int = Field(ge=0)
    returned_rows: int = Field(ge=0)
    columns: list[str]
    records: list[dict[str, Any]]
