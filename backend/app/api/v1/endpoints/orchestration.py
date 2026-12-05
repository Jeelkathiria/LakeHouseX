"""Phase 6 Apache Airflow Orchestration HTTP endpoints."""

from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import PaginationMeta
from app.schemas.orchestration import (
    AirflowHealthResponse,
    OrchestrationSyncRequest,
    OrchestrationTaskListResponse,
    OrchestrationTaskLogResponse,
    OrchestrationTriggerRequest,
    OrchestrationTriggerResponse,
    PipelineCreateRequest,
    PipelineListResponse,
    PipelineResponse,
    PipelineRunListResponse,
    PipelineRunResponse,
)
from app.services.orchestration_service import OrchestrationService, orchestration_service

router = APIRouter(prefix="/orchestration", tags=["Airflow Orchestration"])


def get_orchestration_service() -> OrchestrationService:
    """Dependency provider returning the Phase 6 orchestration service."""
    return orchestration_service


@router.get(
    "/health",
    response_model=AirflowHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Check live Apache Airflow webserver & scheduler health",
)
def airflow_health(
    service: OrchestrationService = Depends(get_orchestration_service),
) -> AirflowHealthResponse:
    """Verify live Apache Airflow API connectivity and scheduler status."""
    return AirflowHealthResponse(**service.get_airflow_health())


@router.post(
    "/pipelines",
    response_model=PipelineResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a LakeHouseX orchestrated pipeline definition",
)
def create_pipeline(
    payload: PipelineCreateRequest,
    db: Session = Depends(get_db),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> PipelineResponse:
    """Create a pipeline definition stored in PostgreSQL."""
    pipeline = service.create_pipeline(db=db, payload=payload)
    return PipelineResponse.model_validate(pipeline)


@router.get(
    "/pipelines",
    response_model=PipelineListResponse,
    status_code=status.HTTP_200_OK,
    summary="List registered LakeHouseX pipelines",
)
def list_pipelines(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    db: Session = Depends(get_db),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> PipelineListResponse:
    """Return paginated pipeline definitions."""
    items, total, total_pages = service.list_pipelines(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
    )
    return PipelineListResponse(
        items=[PipelineResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.post(
    "/trigger",
    response_model=OrchestrationTriggerResponse,
    status_code=status.HTTP_200_OK,
    summary="Trigger an end-to-end medallion workflow DAG run in Apache Airflow",
)
def trigger_pipeline(
    payload: OrchestrationTriggerRequest,
    db: Session = Depends(get_db),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> OrchestrationTriggerResponse:
    """Dispatch a real Airflow DAG run and return tracked `PipelineRun`."""
    run, idempotent_hit = service.trigger_dag_execution(db=db, payload=payload)
    return OrchestrationTriggerResponse(
        run=PipelineRunResponse.model_validate(run),
        idempotent_hit=idempotent_hit,
        message=(
            "Returning existing completed pipeline run."
            if idempotent_hit
            else "Airflow DAG execution triggered and queued cleanly."
        ),
    )


@router.get(
    "/runs",
    response_model=PipelineRunListResponse,
    status_code=status.HTTP_200_OK,
    summary="List orchestrated pipeline execution runs",
)
def list_pipeline_runs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    dataset_id: Optional[uuid.UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status", max_length=40),
    db: Session = Depends(get_db),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> PipelineRunListResponse:
    """Return paginated Airflow-backed pipeline execution history."""
    items, total, total_pages = service.list_runs(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        dataset_id=dataset_id,
        status=status_filter,
    )
    return PipelineRunListResponse(
        items=[PipelineRunResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/runs/{run_id}",
    response_model=PipelineRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Get live pipeline execution status synchronized with Apache Airflow",
)
def get_pipeline_run(
    run_id: uuid.UUID,
    refresh: bool = Query(default=True),
    db: Session = Depends(get_db),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> PipelineRunResponse:
    """Fetch a pipeline run and optionally refresh task/DAG states from Airflow."""
    run = service.get_run(db=db, run_id=run_id, refresh=refresh)
    return PipelineRunResponse.model_validate(run)


@router.get(
    "/runs/{run_id}/tasks",
    response_model=OrchestrationTaskListResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve per-task statuses for an orchestrated pipeline run",
)
def get_pipeline_run_tasks(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> OrchestrationTaskListResponse:
    """Query Airflow REST API for individual task instance statuses."""
    run, tasks = service.get_run_tasks(db=db, run_id=run_id)
    return OrchestrationTaskListResponse(
        run_id=run.id,
        airflow_dag_id=run.airflow_dag_id,
        airflow_dag_run_id=run.airflow_dag_run_id,
        dag_state=run.status,
        tasks=tasks,
    )


@router.get(
    "/runs/{run_id}/logs",
    response_model=OrchestrationTaskLogResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve execution logs for an Airflow DAG task",
)
def get_pipeline_run_logs(
    run_id: uuid.UUID,
    task_id: str = Query(..., min_length=1, max_length=150),
    try_number: int = Query(default=1, ge=1, le=20),
    db: Session = Depends(get_db),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> OrchestrationTaskLogResponse:
    """Fetch real task logs from Apache Airflow for debugging and observability."""
    run, log_text = service.get_run_task_log(
        db=db,
        run_id=run_id,
        task_id=task_id,
        try_number=try_number,
    )
    return OrchestrationTaskLogResponse(
        run_id=run.id,
        airflow_dag_id=run.airflow_dag_id,
        airflow_dag_run_id=run.airflow_dag_run_id,
        task_id=task_id,
        try_number=try_number,
        log_content=log_text,
    )


@router.post(
    "/runs/{run_id}/sync",
    response_model=PipelineRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Persist reconciled task results emitted by Airflow DAG completion",
)
def sync_pipeline_run_from_dag(
    run_id: uuid.UUID,
    payload: OrchestrationSyncRequest,
    db: Session = Depends(get_db),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> PipelineRunResponse:
    """Update `pipeline_runs` metadata with final DAG task states and metrics."""
    run = service.sync_from_dag_callback(db=db, run_id=run_id, payload=payload)
    return PipelineRunResponse.model_validate(run)
