"""Pydantic schemas for Phase 6 Apache Airflow pipeline orchestration and run tracking."""

from datetime import datetime
from typing import Any, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import PaginationMeta


class PipelineCreateRequest(BaseModel):
    """Register or update a LakeHouseX orchestrated pipeline definition."""

    workspace_id: uuid.UUID
    name: str = Field(min_length=1, max_length=150)
    description: Optional[str] = None
    schedule: Optional[str] = Field(default=None, max_length=100)
    configuration: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class PipelineResponse(BaseModel):
    """Registered LakeHouseX pipeline metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    description: Optional[str]
    configuration: dict[str, Any]
    schedule: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PipelineListResponse(BaseModel):
    """Paginated list of LakeHouseX pipelines."""

    items: list[PipelineResponse]
    pagination: PaginationMeta


class OrchestrationTriggerRequest(BaseModel):
    """Request payload to trigger a real Apache Airflow medallion DAG execution."""

    workspace_id: uuid.UUID
    dataset_id: uuid.UUID
    pipeline_id: Optional[uuid.UUID] = None
    pipeline_name: Optional[str] = Field(default=None, max_length=150)
    dag_id: Optional[str] = Field(default=None, max_length=150)
    trigger_source: str = Field(default="manual", max_length=40)
    silver_config: dict[str, Any] = Field(default_factory=dict)
    gold_transformation_ids: list[uuid.UUID] = Field(default_factory=list)
    reprocess_bronze: bool = False
    reprocess_gold: bool = False
    force_rerun: bool = False


class PipelineRunResponse(BaseModel):
    """Tracked LakeHouseX + Apache Airflow pipeline execution record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pipeline_id: uuid.UUID
    workspace_id: Optional[uuid.UUID]
    dataset_id: Optional[uuid.UUID]
    bronze_table_id: Optional[uuid.UUID]
    silver_table_id: Optional[uuid.UUID]
    gold_table_ids: list[str]
    airflow_dag_id: Optional[str]
    airflow_dag_run_id: Optional[str]
    trigger_source: str
    execution_key: Optional[str]
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    duration_ms: Optional[int]
    records_processed: int
    failed_task: Optional[str]
    error_message: Optional[str]
    error_summary: Optional[str]
    task_states: dict[str, Any]
    created_at: datetime


class PipelineRunListResponse(BaseModel):
    """Paginated list of pipeline execution runs."""

    items: list[PipelineRunResponse]
    pagination: PaginationMeta


class OrchestrationTriggerResponse(BaseModel):
    """Response returned when triggering or hitting an idempotent Airflow execution."""

    run: PipelineRunResponse
    idempotent_hit: bool = False
    message: str


class AirflowTaskStatusItem(BaseModel):
    """Task-level status fetched from Apache Airflow REST API."""

    task_id: str
    state: Optional[str]
    try_number: int = 1
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration: Optional[float] = None


class OrchestrationTaskListResponse(BaseModel):
    """Task status summary for an Airflow DAG run."""

    run_id: uuid.UUID
    airflow_dag_id: Optional[str]
    airflow_dag_run_id: Optional[str]
    dag_state: str
    tasks: list[AirflowTaskStatusItem]


class OrchestrationTaskLogResponse(BaseModel):
    """Execution logs fetched from Apache Airflow REST API."""

    run_id: uuid.UUID
    airflow_dag_id: Optional[str]
    airflow_dag_run_id: Optional[str]
    task_id: str
    try_number: int
    log_content: str


class OrchestrationSyncRequest(BaseModel):
    """Callback payload emitted by Airflow `persist_final_status` task."""

    status: str = Field(max_length=40)
    bronze_table_id: Optional[uuid.UUID] = None
    silver_table_id: Optional[uuid.UUID] = None
    gold_table_ids: list[str] = Field(default_factory=list)
    records_processed: int = 0
    failed_task: Optional[str] = None
    error_summary: Optional[str] = None
    task_states: dict[str, Any] = Field(default_factory=dict)


class AirflowHealthResponse(BaseModel):
    """Health status of the Apache Airflow orchestration service."""

    status: str
    airflow_base_url: str
    metadatabase_status: Optional[str] = None
    scheduler_status: Optional[str] = None
