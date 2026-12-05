"""Phase 5 Gold Analytical Lakehouse HTTP endpoints."""

from typing import Optional
import uuid

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.common import PaginationMeta
from app.schemas.lakehouse import (
    GoldExecuteRequest,
    GoldExecuteResponse,
    GoldTableDetailResponse,
    GoldTableListResponse,
    GoldTableSummaryResponse,
    GoldTransformationCreateRequest,
    GoldTransformationListResponse,
    GoldTransformationResponse,
    IcebergTablePreviewResponse,
)
from app.services.gold_service import GoldOrchestratorService, gold_orchestrator_service

router = APIRouter(prefix="/gold", tags=["Gold Lakehouse"])


def get_gold_orchestrator() -> GoldOrchestratorService:
    """Dependency provider returning the Gold orchestrator service."""
    return gold_orchestrator_service


@router.post(
    "/transformations",
    response_model=GoldTransformationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Configure a Gold analytical aggregation transformation",
)
def create_gold_transformation(
    payload: GoldTransformationCreateRequest,
    db: Session = Depends(get_db),
    orchestrator: GoldOrchestratorService = Depends(get_gold_orchestrator),
) -> GoldTransformationResponse:
    """Register a configurable SQL-safe Gold aggregation definition over Silver tables."""
    gt = orchestrator.create_gold_transformation(db=db, payload=payload)
    return GoldTransformationResponse.model_validate(gt)


@router.get(
    "/transformations",
    response_model=GoldTransformationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List configured Gold transformations",
)
def list_gold_transformations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    enabled: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
    orchestrator: GoldOrchestratorService = Depends(get_gold_orchestrator),
) -> GoldTransformationListResponse:
    """Return paginated Gold transformation definitions."""
    items, total, total_pages = orchestrator.list_gold_transformations(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        enabled=enabled,
    )
    return GoldTransformationListResponse(
        items=[GoldTransformationResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.post(
    "/transformations/{transformation_id}/execute",
    response_model=GoldExecuteResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute a configured Gold transformation into an Iceberg Gold table",
)
def execute_gold_transformation(
    transformation_id: uuid.UUID,
    payload: Optional[GoldExecuteRequest] = Body(default=None),
    db: Session = Depends(get_db),
    orchestrator: GoldOrchestratorService = Depends(get_gold_orchestrator),
) -> GoldExecuteResponse:
    """Run Spark aggregations against Silver Iceberg table(s) and write Iceberg Gold output."""
    req = payload or GoldExecuteRequest()
    gold_table, idempotent_hit = orchestrator.execute_gold_transformation(
        db=db,
        transformation_id=transformation_id,
        reprocess=req.reprocess,
    )
    return GoldExecuteResponse(
        gold_table=GoldTableDetailResponse.model_validate(gold_table),
        idempotent_hit=idempotent_hit,
        message=(
            "Returning existing Gold Iceberg table for current Silver snapshots."
            if idempotent_hit
            else "Gold Iceberg aggregation completed successfully."
        ),
    )


@router.get(
    "/tables",
    response_model=GoldTableListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Apache Iceberg Gold tables",
)
def list_gold_tables(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    workspace_id: Optional[uuid.UUID] = Query(default=None),
    search: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
    orchestrator: GoldOrchestratorService = Depends(get_gold_orchestrator),
) -> GoldTableListResponse:
    """Return paginated Gold Iceberg tables."""
    items, total, total_pages = orchestrator.list_gold_tables(
        db=db,
        page=page,
        page_size=page_size,
        workspace_id=workspace_id,
        search=search,
    )
    return GoldTableListResponse(
        items=[GoldTableSummaryResponse.model_validate(item) for item in items],
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


@router.get(
    "/tables/{table_id}",
    response_model=GoldTableDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Gold Iceberg table metadata and schema",
)
def get_gold_table(
    table_id: uuid.UUID,
    db: Session = Depends(get_db),
    orchestrator: GoldOrchestratorService = Depends(get_gold_orchestrator),
) -> GoldTableDetailResponse:
    """Return metadata, snapshot ID, and schema for a Gold Iceberg table."""
    table = orchestrator.get_gold_table(db=db, table_id=table_id)
    return GoldTableDetailResponse.model_validate(table)


@router.get(
    "/tables/{table_id}/preview",
    response_model=IcebergTablePreviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Preview bounded records from an Apache Iceberg Gold table",
)
def preview_gold_table(
    table_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    orchestrator: GoldOrchestratorService = Depends(get_gold_orchestrator),
) -> IcebergTablePreviewResponse:
    """Read bounded analytical rows directly from a Gold Iceberg table."""
    effective_limit = min(limit, settings.transformation_preview_max_rows)
    table, full_name, cols, records, total = orchestrator.preview_gold_table(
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
