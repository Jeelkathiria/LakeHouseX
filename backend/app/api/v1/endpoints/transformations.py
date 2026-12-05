"""Phase 4 PySpark Transformation Engine HTTP endpoints."""

from typing import Optional
import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import PaginationMeta
from app.schemas.transformation import (
    RejectedRecordListResponse,
    RejectedRecordResponse,
    TransformationExecuteRequest,
    TransformationExecuteResponse,
    TransformationMetricResponse,
    TransformationPreviewResponse,
    TransformationRuleCreateRequest,
    TransformationRuleListResponse,
    TransformationRuleResponse,
    TransformationRuleUpdateRequest,
    TransformationRunDetailResponse,
    TransformationRunListResponse,
    TransformationRunSummaryResponse,
)
from app.services.transformation_service import TransformationService, transformation_service

router = APIRouter(prefix="/transformations", tags=["Transformations"])


def get_transformation_service() -> TransformationService:
    """Dependency provider returning the Phase 4 transformation service."""
    return transformation_service


# ----------------------------------------------------------------------
# Transformation Rules Configuration CRUD (declared before /{run_id})
# ----------------------------------------------------------------------


@router.post(
    "/rules",
    response_model=TransformationRuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a configurable transformation rule",
)
def create_transformation_rule(
    payload: TransformationRuleCreateRequest,
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationRuleResponse:
    """Create a workspace-scoped or dataset-scoped reusable transformation rule."""
    rule = service.create_rule(db=db, payload=payload)
    return TransformationRuleResponse.model_validate(rule)


@router.get(
    "/rules",
    response_model=TransformationRuleListResponse,
    status_code=status.HTTP_200_OK,
    summary="List configured transformation rules",
)
def list_transformation_rules(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    dataset_id: Optional[uuid.UUID] = Query(default=None),
    enabled: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationRuleListResponse:
    """Return ordered transformation rules matching workspace/dataset filters."""
    items, total, total_pages = service.list_rules(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        dataset_id=dataset_id,
        enabled=enabled,
    )
    return TransformationRuleListResponse(
        items=[TransformationRuleResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.patch(
    "/rules/{rule_id}",
    response_model=TransformationRuleResponse,
    status_code=status.HTTP_200_OK,
    summary="Update an existing transformation rule",
)
def update_transformation_rule(
    rule_id: uuid.UUID,
    payload: TransformationRuleUpdateRequest,
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationRuleResponse:
    """Update rule configuration, enabled state, or execution order."""
    rule = service.update_rule(db=db, rule_id=rule_id, payload=payload)
    return TransformationRuleResponse.model_validate(rule)


@router.delete(
    "/rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a transformation rule",
)
def delete_transformation_rule(
    rule_id: uuid.UUID,
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> None:
    """Delete a configured transformation rule."""
    service.delete_rule(db=db, rule_id=rule_id)


# ----------------------------------------------------------------------
# Transformation Execution, Inspection, Metrics & Rejected Records
# ----------------------------------------------------------------------


@router.post(
    "/execute/{dataset_id}",
    response_model=TransformationExecuteResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute PySpark transformation engine on a dataset's Bronze Iceberg table",
)
def execute_transformation(
    dataset_id: uuid.UUID,
    payload: Optional[TransformationExecuteRequest] = Body(default=None),
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationExecuteResponse:
    """Execute or return an idempotent PySpark transformation run."""
    request_data = payload or TransformationExecuteRequest()
    run, idempotent_hit, _ = service.execute_dataset_transformation(
        db=db,
        dataset_id=dataset_id,
        payload=request_data,
        persist_staging=True,
    )
    return TransformationExecuteResponse(
        run=TransformationRunDetailResponse.model_validate(run),
        idempotent_hit=idempotent_hit,
        message=(
            "Returning existing completed transformation run."
            if idempotent_hit
            else "Transformation execution completed successfully."
        ),
    )


@router.get(
    "",
    response_model=TransformationRunListResponse,
    status_code=status.HTTP_200_OK,
    summary="List PySpark transformation runs",
)
def list_transformations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    dataset_id: Optional[uuid.UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status", max_length=30),
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationRunListResponse:
    """Return paginated transformation execution runs."""
    items, total, total_pages = service.list_runs(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        dataset_id=dataset_id,
        status=status_filter,
    )
    return TransformationRunListResponse(
        items=[TransformationRunSummaryResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/{run_id}",
    response_model=TransformationRunDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get details and metrics for a transformation run",
)
def get_transformation_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationRunDetailResponse:
    """Return full transformation run metadata, rule snapshot, and metrics."""
    run = service.get_run(db=db, run_id=run_id)
    return TransformationRunDetailResponse.model_validate(run)


@router.get(
    "/{run_id}/metrics",
    response_model=TransformationMetricResponse,
    status_code=status.HTTP_200_OK,
    summary="Get reconciled Spark transformation metrics for a run",
)
def get_transformation_metrics(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationMetricResponse:
    """Return Spark-computed input, processed, rejected, duplicate, and failure counts."""
    metric = service.get_run_metrics(db=db, run_id=run_id)
    return TransformationMetricResponse.model_validate(metric)


@router.get(
    "/{run_id}/rejected-records",
    response_model=RejectedRecordListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get quarantined rejected records for a transformation run",
)
def get_transformation_rejected_records(
    run_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> RejectedRecordListResponse:
    """Return paginated rejected records preserving original payloads and reasons."""
    # Ensure run exists first so missing run ID returns 404
    service.get_run(db=db, run_id=run_id)
    items, total, total_pages = service.list_rejected_records(
        db=db,
        page=page,
        page_size=page_size,
        run_id=run_id,
    )
    return RejectedRecordListResponse(
        items=[RejectedRecordResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/{run_id}/preview",
    response_model=TransformationPreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Preview bounded valid transformed records",
)
def preview_transformation_output(
    run_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationPreviewResponse:
    """Read bounded valid records produced by a PySpark transformation run."""
    effective_limit = min(limit, settings.transformation_preview_max_rows)
    table_name, cols, records, total = service.preview_run_output(
        db=db,
        run_id=run_id,
        limit=effective_limit,
        offset=offset,
    )
    return TransformationPreviewResponse(
        run_id=run_id,
        staged_table_name=table_name,
        limit=effective_limit,
        offset=offset,
        total_rows=total,
        returned_rows=len(records),
        columns=cols,
        records=records,
    )


@router.post(
    "/{run_id}/retry",
    response_model=TransformationExecuteResponse,
    status_code=status.HTTP_200_OK,
    summary="Retry a transformation run using its saved configuration",
)
def retry_transformation_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    service: TransformationService = Depends(get_transformation_service),
) -> TransformationExecuteResponse:
    """Execute a safe retry of a previous transformation run."""
    run, idempotent_hit = service.retry_run(db=db, run_id=run_id)
    return TransformationExecuteResponse(
        run=TransformationRunDetailResponse.model_validate(run),
        idempotent_hit=idempotent_hit,
        message="Transformation retry completed successfully.",
    )
