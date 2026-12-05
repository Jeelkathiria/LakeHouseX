"""Orchestration service for Phase 5 Silver and Rejected Iceberg tables."""

import logging
import math
from typing import Any, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.bronze.iceberg_catalog import format_full_table_name
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AppError,
    DatabaseUnavailableError,
    ResourceNotFoundError,
    SparkProcessingError,
)
from app.lakehouse.silver_service import (
    SilverSparkService,
    build_silver_namespace,
    build_silver_table_name,
)
from app.models.dataset import Dataset
from app.models.rejected_record import RejectedRecordMetadata
from app.models.silver_table import SilverTable
from app.models.transformation_run import TransformationRun
from app.schemas.lakehouse import SilverProcessRequest
from app.schemas.transformation import TransformationExecuteRequest
from app.services.transformation_service import TransformationService, transformation_service

logger = logging.getLogger(__name__)


class SilverOrchestratorService:
    """Promotes transformed Bronze datasets into Silver and Rejected Iceberg tables."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        transform_service: Optional[TransformationService] = None,
        silver_spark: Optional[SilverSparkService] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transform_service = transform_service or transformation_service
        self._silver_spark = silver_spark or SilverSparkService(settings=self._settings)

    def process_dataset_to_silver(
        self,
        *,
        db: Session,
        dataset_id: uuid.UUID,
        payload: SilverProcessRequest,
    ) -> tuple[SilverTable, TransformationRun, bool]:
        """
        Execute Phase 4 transformations and write valid + rejected Iceberg tables to MinIO.

        Idempotent: when an identical Bronze snapshot & rule config already produced the
        registered Silver table and `reprocess=False`, returns `(silver_table, run, True)`.
        """
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            raise ResourceNotFoundError(
                f"Dataset '{dataset_id}' was not found.",
                code="dataset_not_found",
            )

        existing_silver = db.scalar(
            select(SilverTable).where(
                SilverTable.workspace_id == dataset.workspace_id,
                SilverTable.dataset_id == dataset.id,
            )
        )

        tr_payload = TransformationExecuteRequest(
            rules=payload.rules,
            schema_targets=payload.schema_targets,
            expected_columns=payload.expected_columns,
            strict_columns=payload.strict_columns,
            duplicate_check_keys=payload.duplicate_check_keys,
            reprocess=payload.reprocess,
        )

        # First check if Phase 4 already completed for this exact config AND Silver already points to it
        run, idempotent_tr, engine_out = self._transform_service.execute_dataset_transformation(
            db=db,
            dataset_id=dataset_id,
            payload=tr_payload,
            persist_staging=False,
        )

        if (
            idempotent_tr
            and not payload.reprocess
            and existing_silver is not None
            and existing_silver.latest_transformation_run_id == run.id
        ):
            return existing_silver, run, True

        # If Phase 4 had already completed earlier (idempotent_tr=True) before Silver was written,
        # re-run engine cleanly with reprocess=True to obtain DataFrames for Silver Iceberg write.
        if engine_out is None:
            tr_payload.reprocess = True
            run, _, engine_out = self._transform_service.execute_dataset_transformation(
                db=db,
                dataset_id=dataset_id,
                payload=tr_payload,
                persist_staging=False,
                is_retry=False,
            )

        assert engine_out is not None
        exec_result, valid_df, rejected_df = engine_out

        target_ns = (
            existing_silver.namespace
            if existing_silver is not None
            else build_silver_namespace(dataset.workspace_id)
        )
        target_tbl = (
            existing_silver.table_name
            if existing_silver is not None
            else build_silver_table_name(dataset.name, dataset.id)
        )

        try:
            write_outcome = self._silver_spark.write_silver_and_rejected(
                catalog_name=self._settings.iceberg_catalog_name,
                workspace_id=dataset.workspace_id,
                dataset_id=dataset.id,
                dataset_name=dataset.name,
                valid_df=valid_df,
                rejected_df=rejected_df,
                rejected_count=exec_result.rejected_records,
                write_mode=payload.write_mode,
                silver_namespace=target_ns,
                silver_table_name=target_tbl,
            )

            silver_table = existing_silver
            if silver_table is None:
                silver_table = SilverTable(
                    workspace_id=dataset.workspace_id,
                    dataset_id=dataset.id,
                    bronze_table_id=run.bronze_table_id,
                    latest_transformation_run_id=run.id,
                    table_name=write_outcome.silver_table_name,
                    namespace=write_outcome.silver_namespace,
                    catalog_name=write_outcome.catalog_name,
                    warehouse_location=self._settings.iceberg_warehouse_uri,
                    rejected_table_name=write_outcome.rejected_full_table_name,
                    rejected_record_count=write_outcome.rejected_record_count,
                    iceberg_format_version=2,
                    current_snapshot_id=write_outcome.silver_snapshot_id,
                    rejected_snapshot_id=write_outcome.rejected_snapshot_id,
                    schema_json=write_outcome.silver_schema_json,
                    record_count=write_outcome.silver_record_count,
                )
                db.add(silver_table)
                db.flush()
            else:
                silver_table.latest_transformation_run_id = run.id
                silver_table.warehouse_location = self._settings.iceberg_warehouse_uri
                silver_table.rejected_table_name = write_outcome.rejected_full_table_name
                silver_table.rejected_record_count = write_outcome.rejected_record_count
                silver_table.current_snapshot_id = write_outcome.silver_snapshot_id
                silver_table.rejected_snapshot_id = write_outcome.rejected_snapshot_id
                silver_table.schema_json = write_outcome.silver_schema_json
                silver_table.record_count = write_outcome.silver_record_count

            run.silver_table_id = silver_table.id
            db.commit()
            db.refresh(silver_table)
            loaded_run = self._transform_service.get_run(db=db, run_id=run.id)
            return silver_table, loaded_run, False
        except AppError:
            db.rollback()
            raise
        except SQLAlchemyError as exc:
            db.rollback()
            raise DatabaseUnavailableError(
                "Failed to persist Silver Iceberg table metadata."
            ) from exc
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            logger.exception("Silver processing failed unexpectedly: %s", exc.__class__.__name__)
            raise SparkProcessingError(
                "Silver layer processing failed unexpectedly.",
                code="silver_processing_failed",
                status_code=500,
            ) from exc

    def list_silver_tables(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        search: Optional[str] = None,
    ) -> tuple[list[SilverTable], int, int]:
        """Return paginated Silver Iceberg tables matching filters."""
        filters = []
        if workspace_id is not None:
            filters.append(SilverTable.workspace_id == workspace_id)
        if search and search.strip():
            filters.append(SilverTable.table_name.ilike(f"%{search.strip()}%"))

        count_stmt = select(func.count()).select_from(SilverTable)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(SilverTable)
            .where(*filters)
            .order_by(SilverTable.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_silver_table(self, *, db: Session, table_id: uuid.UUID) -> SilverTable:
        """Return SilverTable metadata or raise 404."""
        table = db.get(SilverTable, table_id)
        if table is None:
            raise ResourceNotFoundError(
                f"Silver table '{table_id}' was not found.",
                code="silver_table_not_found",
            )
        return table

    def preview_silver_table(
        self,
        *,
        db: Session,
        table_id: uuid.UUID,
        limit: int,
        offset: int = 0,
    ) -> tuple[SilverTable, str, list[str], list[dict[str, Any]], int]:
        """Read bounded preview rows from a Silver Apache Iceberg table."""
        table = self.get_silver_table(db=db, table_id=table_id)
        cols, records, total = self._silver_spark.preview_iceberg_table(
            catalog_name=table.catalog_name,
            namespace=table.namespace,
            table_name=table.table_name,
            limit=limit,
            offset=offset,
        )
        full_name = format_full_table_name(table.catalog_name, table.namespace, table.table_name)
        return table, full_name, cols, records, total

    def list_rejected_records(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        dataset_id: Optional[uuid.UUID] = None,
        run_id: Optional[uuid.UUID] = None,
    ) -> tuple[list[RejectedRecordMetadata], int, int]:
        """List quarantined rejected records across Silver/Transformations."""
        return self._transform_service.list_rejected_records(
            db=db,
            page=page,
            page_size=page_size,
            workspace_id=workspace_id,
            dataset_id=dataset_id,
            run_id=run_id,
        )


silver_orchestrator_service = SilverOrchestratorService()
