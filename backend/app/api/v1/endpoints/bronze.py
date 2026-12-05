"""Bronze Data Lakehouse HTTP endpoints (Iceberg processing, tables, and previews)."""

from typing import Optional
import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.ingestion import get_storage_service
from app.bronze.iceberg_catalog import format_full_table_name
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.bronze import (
    BronzeProcessingListResponse,
    BronzeProcessingSummaryResponse,
    BronzeProcessRequest,
    BronzeProcessResponse,
    BronzeTableDetailResponse,
    BronzeTableListResponse,
    BronzeTablePreviewResponse,
    BronzeTableSummaryResponse,
)
from app.schemas.common import PaginationMeta
from app.services.bronze_orchestrator import BronzeOrchestratorService, bronze_orchestrator_service
from app.services.storage_service import MinIOStorageService

router = APIRouter(prefix="/bronze", tags=["Bronze Lakehouse"])


def get_bronze_orchestrator() -> BronzeOrchestratorService:
    """Dependency provider returning the Bronze orchestration service."""
    return bronze_orchestrator_service


@router.post(
    "/process/{dataset_id}",
    response_model=BronzeProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Process an ingested raw dataset into an Apache Iceberg Bronze table",
)
def process_dataset_to_bronze(
    dataset_id: uuid.UUID,
    payload: Optional[BronzeProcessRequest] = Body(default=None),
    db: Session = Depends(get_db),
    storage_service: MinIOStorageService = Depends(get_storage_service),
    orchestrator: BronzeOrchestratorService = Depends(get_bronze_orchestrator),
) -> BronzeProcessResponse:
    """Trigger or return an idempotent Bronze Iceberg processing run for a dataset."""
    request_data = payload or BronzeProcessRequest()
    processing, bronze_table, idempotent_hit = orchestrator.process_dataset(
        db=db,
        storage_service=storage_service,
        dataset_id=dataset_id,
        ingestion_job_id=request_data.ingestion_job_id,
        reprocess=request_data.reprocess,
    )
    message = (
        "Returning existing completed Bronze Iceberg processing run."
        if idempotent_hit
        else "Bronze Iceberg processing completed successfully."
    )
    return BronzeProcessResponse(
        processing=BronzeProcessingSummaryResponse.model_validate(processing),
        bronze_table=(
            BronzeTableDetailResponse.model_validate(bronze_table)
            if bronze_table is not None
            else None
        ),
        idempotent_hit=idempotent_hit,
        message=message,
    )


@router.get(
    "/tables",
    response_model=BronzeTableListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Apache Iceberg Bronze tables",
)
def list_bronze_tables(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    orchestrator: BronzeOrchestratorService = Depends(get_bronze_orchestrator),
) -> BronzeTableListResponse:
    """Return paginated Apache Iceberg Bronze tables with optional filtering."""
    items, total, total_pages = orchestrator.list_bronze_tables(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        search=search,
    )
    return BronzeTableListResponse(
        items=[BronzeTableSummaryResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/tables/{table_id}",
    response_model=BronzeTableDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Bronze Iceberg table metadata and schema",
)
def get_bronze_table(
    table_id: uuid.UUID,
    db: Session = Depends(get_db),
    orchestrator: BronzeOrchestratorService = Depends(get_bronze_orchestrator),
) -> BronzeTableDetailResponse:
    """Return detailed metadata and Iceberg schema for a Bronze table."""
    table = orchestrator.get_bronze_table(db=db, table_id=table_id)
    return BronzeTableDetailResponse.model_validate(table)


@router.get(
    "/tables/{table_id}/preview",
    response_model=BronzeTablePreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Preview bounded records from an Apache Iceberg Bronze table",
)
def preview_bronze_table(
    table_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    orchestrator: BronzeOrchestratorService = Depends(get_bronze_orchestrator),
) -> BronzeTablePreviewResponse:
    """Read bounded records directly from the Iceberg Bronze table via Spark."""
    effective_limit = min(limit, settings.bronze_preview_max_rows)
    table, full_name, columns, records, total_rows = orchestrator.preview_bronze_table(
        db=db,
        table_id=table_id,
        limit=effective_limit,
        offset=offset,
    )
    return BronzeTablePreviewResponse(
        table_id=table.id,
        full_table_name=full_name or format_full_table_name(
            table.catalog_name, table.namespace, table.table_name
        ),
        current_snapshot_id=table.current_snapshot_id,
        limit=effective_limit,
        offset=offset,
        total_rows=total_rows,
        returned_rows=len(records),
        columns=columns,
        records=records,
    )


@router.get(
    "/processing",
    response_model=BronzeProcessingListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Bronze processing runs",
)
def list_bronze_processing(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    dataset_id: Optional[uuid.UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status", max_length=30),
    db: Session = Depends(get_db),
    orchestrator: BronzeOrchestratorService = Depends(get_bronze_orchestrator),
) -> BronzeProcessingListResponse:
    """Return paginated Bronze processing run history."""
    items, total, total_pages = orchestrator.list_processing_runs(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        dataset_id=dataset_id,
        status=status_filter,
    )
    return BronzeProcessingListResponse(
        items=[BronzeProcessingSummaryResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/processing/{processing_id}",
    response_model=BronzeProcessingSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Bronze processing run status and details",
)
def get_bronze_processing(
    processing_id: uuid.UUID,
    db: Session = Depends(get_db),
    orchestrator: BronzeOrchestratorService = Depends(get_bronze_orchestrator),
) -> BronzeProcessingSummaryResponse:
    """Return metadata and status for a single Bronze processing run."""
    run = orchestrator.get_processing_run(db=db, processing_id=processing_id)
    return BronzeProcessingSummaryResponse.model_validate(run)
