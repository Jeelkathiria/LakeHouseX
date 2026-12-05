"""Orchestration service for Phase 5 configurable Gold analytical datasets."""

from datetime import datetime, timezone
import hashlib
import json
import logging
import math
from typing import Any, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.bronze.iceberg_catalog import format_full_table_name
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AppError,
    BronzeProcessingConflictError,
    DatabaseUnavailableError,
    FileValidationError,
    ResourceNotFoundError,
    SparkProcessingError,
)
from app.lakehouse.gold_engine import GoldSparkService, build_gold_table_name
from app.lakehouse.silver_service import SilverSparkService
from app.models.gold_table import GoldTable
from app.models.gold_transformation import GoldTransformation
from app.models.silver_table import SilverTable
from app.models.workspace import Workspace
from app.schemas.lakehouse import GoldTransformationCreateRequest

logger = logging.getLogger(__name__)


def _compute_gold_execution_key(
    *,
    transformation: GoldTransformation,
    silver_tables: list[SilverTable],
) -> str:
    """Hash Gold config + input Silver snapshots so repeat calls stay idempotent."""
    payload = {
        "id": str(transformation.id),
        "updated_at": transformation.updated_at.isoformat() if transformation.updated_at else "",
        "inputs": [
            {"id": str(t.id), "snapshot": t.current_snapshot_id or "none"}
            for t in sorted(silver_tables, key=lambda x: str(x.id))
        ],
        "output_table_name": transformation.output_table_name,
        "write_mode": transformation.write_mode,
        "grouping_columns": transformation.grouping_columns,
        "aggregations": transformation.aggregations,
        "derived_columns": transformation.derived_columns,
    }
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class GoldOrchestratorService:
    """Manages configurable Gold transformation definitions and Iceberg Gold tables."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        gold_spark: Optional[GoldSparkService] = None,
        preview_spark: Optional[SilverSparkService] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._gold_spark = gold_spark or GoldSparkService(settings=self._settings)
        self._preview_spark = preview_spark or SilverSparkService(settings=self._settings)

    def create_gold_transformation(
        self,
        *,
        db: Session,
        payload: GoldTransformationCreateRequest,
    ) -> GoldTransformation:
        """Validate and persist a configurable Gold analytical transformation."""
        ws = db.get(Workspace, payload.workspace_id)
        if ws is None:
            raise ResourceNotFoundError(
                f"Workspace '{payload.workspace_id}' was not found.",
                code="workspace_not_found",
            )

        silver_tables = list(
            db.scalars(
                select(SilverTable).where(
                    SilverTable.workspace_id == payload.workspace_id,
                    SilverTable.id.in_(payload.input_silver_table_ids),
                )
            ).all()
        )
        found_ids = {t.id for t in silver_tables}
        missing = [str(tid) for tid in payload.input_silver_table_ids if tid not in found_ids]
        if missing:
            raise ResourceNotFoundError(
                f"Input Silver table(s) not found in workspace: {', '.join(missing)}",
                code="silver_table_not_found",
            )

        # Safe table output name sanitization
        normalized_output = build_gold_table_name(payload.output_table_name)

        gt = GoldTransformation(
            workspace_id=payload.workspace_id,
            name=payload.name.strip(),
            description=payload.description,
            input_silver_table_ids=[str(tid) for tid in payload.input_silver_table_ids],
            join_config=payload.join_config,
            selected_columns=payload.selected_columns,
            grouping_columns=payload.grouping_columns,
            aggregations=payload.aggregations,
            derived_columns=payload.derived_columns,
            filter_conditions=payload.filter_conditions,
            order_by=payload.order_by,
            result_limit=payload.result_limit,
            output_table_name=normalized_output,
            write_mode=payload.write_mode,
            enabled=payload.enabled,
        )
        try:
            db.add(gt)
            db.commit()
            db.refresh(gt)
            return gt
        except IntegrityError as exc:
            db.rollback()
            raise BronzeProcessingConflictError(
                f"A Gold transformation named '{payload.name}' already exists in this workspace.",
                code="duplicate_gold_transformation",
            ) from exc

    def list_gold_transformations(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        enabled: Optional[bool] = None,
    ) -> tuple[list[GoldTransformation], int, int]:
        """Return paginated Gold transformation definitions."""
        filters = []
        if workspace_id is not None:
            filters.append(GoldTransformation.workspace_id == workspace_id)
        if enabled is not None:
            filters.append(GoldTransformation.enabled == enabled)

        count_stmt = select(func.count()).select_from(GoldTransformation)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(GoldTransformation)
            .where(*filters)
            .order_by(GoldTransformation.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_gold_transformation(
        self,
        *,
        db: Session,
        transformation_id: uuid.UUID,
    ) -> GoldTransformation:
        """Fetch a GoldTransformation definition or raise 404."""
        gt = db.get(GoldTransformation, transformation_id)
        if gt is None:
            raise ResourceNotFoundError(
                f"Gold transformation '{transformation_id}' was not found.",
                code="gold_transformation_not_found",
            )
        return gt

    def execute_gold_transformation(
        self,
        *,
        db: Session,
        transformation_id: uuid.UUID,
        reprocess: bool = False,
    ) -> tuple[GoldTable, bool]:
        """Execute a Gold transformation against Silver Iceberg table(s) and update GoldTable."""
        gt = self.get_gold_transformation(db=db, transformation_id=transformation_id)
        if not gt.enabled:
            raise FileValidationError(
                f"Gold transformation '{gt.name}' is disabled.",
                code="gold_transformation_disabled",
            )

        silver_uuids = [uuid.UUID(s) for s in gt.input_silver_table_ids]
        silver_map = {
            t.id: t
            for t in db.scalars(
                select(SilverTable).where(
                    SilverTable.workspace_id == gt.workspace_id,
                    SilverTable.id.in_(silver_uuids),
                )
            ).all()
        }
        ordered_silvers: list[SilverTable] = []
        for sid in silver_uuids:
            tbl = silver_map.get(sid)
            if tbl is None:
                raise ResourceNotFoundError(
                    f"Input Silver table '{sid}' is missing.",
                    code="silver_table_not_found",
                )
            ordered_silvers.append(tbl)

        exec_key = _compute_gold_execution_key(
            transformation=gt,
            silver_tables=ordered_silvers,
        )
        existing_gold = db.scalar(
            select(GoldTable).where(
                GoldTable.workspace_id == gt.workspace_id,
                GoldTable.gold_transformation_id == gt.id,
            )
        )
        if existing_gold is not None and existing_gold.last_execution_key == exec_key and not reprocess:
            return existing_gold, True

        input_specs = [
            {
                "table_id": str(s.id),
                "full_table_name": format_full_table_name(s.catalog_name, s.namespace, s.table_name),
            }
            for s in ordered_silvers
        ]

        try:
            outcome = self._gold_spark.execute_gold_transformation(
                catalog_name=self._settings.iceberg_catalog_name,
                workspace_id=gt.workspace_id,
                transformation_id=gt.id,
                input_tables=input_specs,
                join_config=dict(gt.join_config or {}),
                selected_columns=list(gt.selected_columns or []),
                grouping_columns=list(gt.grouping_columns or []),
                aggregations=list(gt.aggregations or []),
                derived_columns=list(gt.derived_columns or []),
                filter_conditions=list(gt.filter_conditions or []),
                order_by=list(gt.order_by or []),
                result_limit=gt.result_limit,
                output_table_name=gt.output_table_name,
                write_mode=gt.write_mode,
            )

            now = datetime.now(timezone.utc)
            gold_table = existing_gold
            if gold_table is None:
                gold_table = GoldTable(
                    workspace_id=gt.workspace_id,
                    gold_transformation_id=gt.id,
                    table_name=outcome.table_name,
                    namespace=outcome.namespace,
                    catalog_name=outcome.catalog_name,
                    warehouse_location=self._settings.iceberg_warehouse_uri,
                    iceberg_format_version=2,
                    current_snapshot_id=outcome.current_snapshot_id,
                    schema_json=outcome.schema_json,
                    record_count=outcome.record_count,
                    last_execution_key=exec_key,
                    last_executed_at=now,
                )
                db.add(gold_table)
            else:
                gold_table.table_name = outcome.table_name
                gold_table.namespace = outcome.namespace
                gold_table.catalog_name = outcome.catalog_name
                gold_table.warehouse_location = self._settings.iceberg_warehouse_uri
                gold_table.current_snapshot_id = outcome.current_snapshot_id
                gold_table.schema_json = outcome.schema_json
                gold_table.record_count = outcome.record_count
                gold_table.last_execution_key = exec_key
                gold_table.last_executed_at = now

            db.commit()
            db.refresh(gold_table)
            return gold_table, False
        except AppError:
            db.rollback()
            raise
        except SQLAlchemyError as exc:
            db.rollback()
            raise DatabaseUnavailableError(
                "Failed to persist Gold Iceberg table metadata."
            ) from exc
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.exception("Gold execution failed unexpectedly: %s", exc.__class__.__name__)
            raise SparkProcessingError(
                "Gold analytical transformation failed unexpectedly.",
                code="gold_execution_failed",
                status_code=500,
            ) from exc

    def list_gold_tables(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        search: Optional[str] = None,
    ) -> tuple[list[GoldTable], int, int]:
        """Return paginated Gold Iceberg tables matching filters."""
        filters = []
        if workspace_id is not None:
            filters.append(GoldTable.workspace_id == workspace_id)
        if search and search.strip():
            filters.append(GoldTable.table_name.ilike(f"%{search.strip()}%"))

        count_stmt = select(func.count()).select_from(GoldTable)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(GoldTable)
            .where(*filters)
            .order_by(GoldTable.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_gold_table(self, *, db: Session, table_id: uuid.UUID) -> GoldTable:
        """Return GoldTable metadata or raise 404."""
        table = db.get(GoldTable, table_id)
        if table is None:
            raise ResourceNotFoundError(
                f"Gold table '{table_id}' was not found.",
                code="gold_table_not_found",
            )
        return table

    def preview_gold_table(
        self,
        *,
        db: Session,
        table_id: uuid.UUID,
        limit: int,
        offset: int = 0,
    ) -> tuple[GoldTable, str, list[str], list[dict[str, Any]], int]:
        """Read bounded rows from a Gold Apache Iceberg table."""
        table = self.get_gold_table(db=db, table_id=table_id)
        cols, records, total = self._preview_spark.preview_iceberg_table(
            catalog_name=table.catalog_name,
            namespace=table.namespace,
            table_name=table.table_name,
            limit=limit,
            offset=offset,
        )
        full_name = format_full_table_name(table.catalog_name, table.namespace, table.table_name)
        return table, full_name, cols, records, total


gold_orchestrator_service = GoldOrchestratorService()
