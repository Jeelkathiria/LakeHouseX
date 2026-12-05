"""Phase 5 Silver Lakehouse & Rejected Records HTTP endpoints."""

from typing import Optional
import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import PaginationMeta
from app.schemas.lakehouse import (
    IcebergTablePreviewResponse,
    SilverProcessRequest,
    SilverProcessResponse,
    SilverTableDetailResponse,
    SilverTableListResponse,
    SilverTableSummaryResponse,
)
from app.schemas.transformation import (
    RejectedRecordListResponse,
    RejectedRecordResponse,
    TransformationRunDetailResponse,
)
from app.services.silver_service import SilverOrchestratorService, silver_orchestrator_service

router = APIRouter(prefix="/silver", tags=["Silver Lakehouse"])


def get_silver_orchestrator() -> SilverOrchestratorService:
    """Dependency provider returning the Silver orchestrator service."""
    return silver_orchestrator_service


@router.post(
    "/process/{dataset_id}",
    response_model=SilverProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Transform a Bronze dataset and write cleaned Silver + Rejected Iceberg tables",
)
def process_dataset_to_silver(
    dataset_id: uuid.UUID,
    payload: Optional[SilverProcessRequest] = Body(default=None),
    db: Session = Depends(get_db),
    orchestrator: SilverOrchestratorService = Depends(get_silver_orchestrator),
) -> SilverProcessResponse:
    """Execute Phase 4 transformations and persist valid + rejected Iceberg tables."""
    req = payload or SilverProcessRequest()
    silver_table, run, idempotent_hit = orchestrator.process_dataset_to_silver(
        db=db,
        dataset_id=dataset_id,
        payload=req,
    )
    return SilverProcessResponse(
        silver_table=SilverTableDetailResponse.model_validate(silver_table),
        transformation_run=TransformationRunDetailResponse.model_validate(run),
        idempotent_hit=idempotent_hit,
        message=(
            "Returning existing Silver Iceberg table for current Bronze snapshot."
            if idempotent_hit
            else "Silver Iceberg processing completed successfully."
        ),
    )


@router.get(
    "/tables",
    response_model=SilverTableListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Apache Iceberg Silver tables",
)
def list_silver_tables(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    orchestrator: SilverOrchestratorService = Depends(get_silver_orchestrator),
) -> SilverTableListResponse:
    """Return paginated Silver Iceberg tables."""
    items, total, total_pages = orchestrator.list_silver_tables(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        search=search,
    )
    return SilverTableListResponse(
        items=[SilverTableSummaryResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/tables/{table_id}",
    response_model=SilverTableDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Silver Iceberg table metadata and schema",
)
def get_silver_table(
    table_id: uuid.UUID,
    db: Session = Depends(get_db),
    orchestrator: SilverOrchestratorService = Depends(get_silver_orchestrator),
) -> SilverTableDetailResponse:
    """Return metadata, snapshot ID, and schema for a Silver Iceberg table."""
    table = orchestrator.get_silver_table(db=db, table_id=table_id)
    return SilverTableDetailResponse.model_validate(table)


@router.get(
    "/tables/{table_id}/preview",
    response_model=IcebergTablePreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Preview bounded records from an Apache Iceberg Silver table",
)
def preview_silver_table(
    table_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    orchestrator: SilverOrchestratorService = Depends(get_silver_orchestrator),
) -> IcebergTablePreviewResponse:
    """Read bounded cleaned records directly from a Silver Iceberg table."""
    effective_limit = min(limit, settings.transformation_preview_max_rows)
    table, full_name, cols, records, total = orchestrator.preview_silver_table(
        db=db,
        table_id=table_id,
        limit=effective_limit,
        offset=offset,
    )
    return IcebergTablePreviewResponse(
        table_id=table.id,
        full_table_name=full_name,
        current_snapshot_id=table.current_snapshot_id,
        limit=effective_limit,
        offset=offset,
        total_rows=total,
        returned_rows=len(records),
        columns=cols,
        records=records,
    )


@router.get(
    "/rejected-records",
    response_model=RejectedRecordListResponse,
    status_code=status.HTTP_200_OK,
    summary="Query quarantined rejected records across Silver runs",
)
def list_silver_rejected_records(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    dataset_id: Optional[uuid.UUID] = Query(default=None),
    transformation_run_id: Optional[uuid.UUID] = Query(default=None),
    db: Session = Depends(get_db),
    orchestrator: SilverOrchestratorService = Depends(get_silver_orchestrator),
) -> RejectedRecordListResponse:
    """Return paginated quarantined rejected records with original payloads and reasons."""
    items, total, total_pages = orchestrator.list_rejected_records(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        dataset_id=dataset_id,
        run_id=transformation_run_id,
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
