"""Orchestration service for Phase 4 transformation rules, execution, metrics, and rejections."""

from datetime import datetime, timezone
import logging
import math
from typing import Any, Optional
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AppError,
    BronzeProcessingConflictError,
    DatabaseUnavailableError,
    ResourceNotFoundError,
    SparkProcessingError,
)
from app.models.bronze_table import BronzeTable
from app.models.dataset import Dataset
from app.models.rejected_record import RejectedRecordMetadata
from app.models.transformation_metric import TransformationMetric
from app.models.transformation_rule import TransformationRule
from app.models.transformation_run import TransformationRun
from app.schemas.transformation import (
    InlineTransformationRuleSchema,
    TransformationExecuteRequest,
    TransformationRuleCreateRequest,
    TransformationRuleUpdateRequest,
)
from app.transformations.engine import TransformationEngine, TransformationExecutionResult
from app.transformations.rule_types import TransformationRuleSpec, compute_execution_key

logger = logging.getLogger(__name__)


def _sanitize_error(exc: Exception) -> str:
    msg = str(exc).strip() or exc.__class__.__name__
    return msg[:1000]


def _elapsed_ms(start: datetime, end: datetime) -> int:
    s = start if start.tzinfo else start.replace(tzinfo=timezone.utc)
    e = end if end.tzinfo else end.replace(tzinfo=timezone.utc)
    return max(0, int((e - s).total_seconds() * 1000))


class TransformationService:
    """Business logic coordinating configurable Spark transformations and PostgreSQL tracking."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        engine: Optional[TransformationEngine] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._engine = engine or TransformationEngine(settings=self._settings)

    # ------------------------------------------------------------------
    # Rule Configuration CRUD
    # ------------------------------------------------------------------
    def create_rule(
        self,
        *,
        db: Session,
        payload: TransformationRuleCreateRequest,
    ) -> TransformationRule:
        """Create and persist a reusable transformation rule."""
        if payload.dataset_id is not None:
            dataset = db.get(Dataset, payload.dataset_id)
            if dataset is None or dataset.workspace_id != payload.workspace_id:
                raise ResourceNotFoundError(
                    f"Dataset '{payload.dataset_id}' was not found in workspace '{payload.workspace_id}'.",
                    code="dataset_not_found",
                )

        rule = TransformationRule(
            workspace_id=payload.workspace_id,
            dataset_id=payload.dataset_id,
            name=payload.name.strip(),
            column_name=payload.column_name.strip() if payload.column_name else None,
            transformation_type=payload.transformation_type,
            configuration=payload.configuration,
            enabled=payload.enabled,
            execution_order=payload.execution_order,
        )
        db.add(rule)
        db.commit()
        db.refresh(rule)
        return rule

    def list_rules(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        dataset_id: Optional[uuid.UUID] = None,
        enabled: Optional[bool] = None,
    ) -> tuple[list[TransformationRule], int, int]:
        """Return paginated transformation rules matching filters."""
        filters = []
        if workspace_id is not None:
            filters.append(TransformationRule.workspace_id == workspace_id)
        if dataset_id is not None:
            filters.append(TransformationRule.dataset_id == dataset_id)
        if enabled is not None:
            filters.append(TransformationRule.enabled == enabled)

        count_stmt = select(func.count()).select_from(TransformationRule)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(TransformationRule)
            .where(*filters)
            .order_by(TransformationRule.execution_order.asc(), TransformationRule.created_at.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def update_rule(
        self,
        *,
        db: Session,
        rule_id: uuid.UUID,
        payload: TransformationRuleUpdateRequest,
    ) -> TransformationRule:
        """Update properties of an existing transformation rule."""
        rule = db.get(TransformationRule, rule_id)
        if rule is None:
            raise ResourceNotFoundError(
                f"Transformation rule '{rule_id}' was not found.",
                code="transformation_rule_not_found",
            )
        if payload.name is not None:
            rule.name = payload.name.strip()
        if payload.column_name is not None:
            rule.column_name = payload.column_name.strip() or None
        if payload.configuration is not None:
            rule.configuration = payload.configuration
        if payload.enabled is not None:
            rule.enabled = payload.enabled
        if payload.execution_order is not None:
            rule.execution_order = payload.execution_order
        db.commit()
        db.refresh(rule)
        return rule

    def delete_rule(self, *, db: Session, rule_id: uuid.UUID) -> None:
        """Delete a configured transformation rule."""
        rule = db.get(TransformationRule, rule_id)
        if rule is None:
            raise ResourceNotFoundError(
                f"Transformation rule '{rule_id}' was not found.",
                code="transformation_rule_not_found",
            )
        db.delete(rule)
        db.commit()

    # ------------------------------------------------------------------
    # Rule Resolution & Execution
    # ------------------------------------------------------------------
    def _resolve_rule_specs(
        self,
        *,
        db: Session,
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        inline_rules: Optional[list[InlineTransformationRuleSchema]],
    ) -> list[TransformationRuleSpec]:
        """Resolve ordered rules from inline payload or persisted workspace/dataset definitions."""
        if inline_rules is not None:
            return [
                TransformationRuleSpec(
                    rule_id=r.rule_id or str(uuid.uuid4()),
                    name=r.name,
                    column_name=r.column_name,
                    transformation_type=r.transformation_type,
                    configuration=r.configuration,
                    enabled=r.enabled,
                    execution_order=r.execution_order,
                )
                for r in inline_rules
            ]

        persisted = list(
            db.scalars(
                select(TransformationRule)
                .where(
                    TransformationRule.workspace_id == workspace_id,
                    TransformationRule.enabled.is_(True),
                    or_(
                        TransformationRule.dataset_id == dataset_id,
                        TransformationRule.dataset_id.is_(None),
                    ),
                )
                .order_by(TransformationRule.execution_order.asc(), TransformationRule.created_at.asc())
            ).all()
        )
        return [
            TransformationRuleSpec(
                rule_id=str(r.id),
                name=r.name,
                column_name=r.column_name,
                transformation_type=r.transformation_type,
                configuration=dict(r.configuration or {}),
                enabled=r.enabled,
                execution_order=r.execution_order,
            )
            for r in persisted
        ]

    def execute_dataset_transformation(
        self,
        *,
        db: Session,
        dataset_id: uuid.UUID,
        payload: TransformationExecuteRequest,
        persist_staging: bool = True,
        is_retry: bool = False,
        retry_count: int = 0,
        parent_run_id: Optional[uuid.UUID] = None,
    ) -> tuple[TransformationRun, bool, Optional[Any]]:
        """
        Execute PySpark transformations on the dataset's Bronze Iceberg table.

        Returns `(TransformationRun, idempotent_hit, engine_tuple_or_none)` where
        `engine_tuple_or_none` is `(result, valid_df, rejected_df)` on fresh execution.
        """
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            raise ResourceNotFoundError(
                f"Dataset '{dataset_id}' was not found.",
                code="dataset_not_found",
            )

        bronze_table = db.scalar(
            select(BronzeTable).where(
                BronzeTable.workspace_id == dataset.workspace_id,
                BronzeTable.dataset_id == dataset.id,
            )
        )
        if bronze_table is None:
            raise ResourceNotFoundError(
                f"No Bronze Iceberg table exists for dataset '{dataset_id}'. Process Bronze first.",
                code="bronze_table_not_found",
            )

        rule_specs = self._resolve_rule_specs(
            db=db,
            workspace_id=dataset.workspace_id,
            dataset_id=dataset.id,
            inline_rules=payload.rules,
        )

        dup_policy = next(
            (
                str(r.configuration.get("mode", "remove"))
                for r in rule_specs
                if r.enabled and r.transformation_type == "deduplicate"
            ),
            "retain",
        )
        exec_key = compute_execution_key(
            workspace_id=dataset.workspace_id,
            dataset_id=dataset.id,
            bronze_snapshot_id=bronze_table.current_snapshot_id,
            schema_targets=payload.schema_targets,
            rules=rule_specs,
            duplicate_policy=dup_policy,
        )

        existing_runs = list(
            db.scalars(
                select(TransformationRun)
                .options(joinedload(TransformationRun.metric))
                .where(
                    TransformationRun.workspace_id == dataset.workspace_id,
                    TransformationRun.dataset_id == dataset.id,
                    TransformationRun.execution_key == exec_key,
                )
                .order_by(TransformationRun.created_at.desc())
            ).all()
        )

        for existing in existing_runs:
            if existing.status in {"PENDING", "RUNNING"}:
                raise BronzeProcessingConflictError(
                    f"Transformation run '{existing.id}' is already {existing.status} for this configuration.",
                    code="transformation_conflict",
                )

        if not payload.reprocess and not is_retry:
            latest_completed = next((r for r in existing_runs if r.status == "COMPLETED"), None)
            if latest_completed is not None:
                return latest_completed, True, None

        rules_snapshot = {
            "rules": [r.to_dict() for r in rule_specs],
            "schema_targets": payload.schema_targets,
            "expected_columns": payload.expected_columns,
            "strict_columns": payload.strict_columns,
            "duplicate_check_keys": payload.duplicate_check_keys,
        }

        run = TransformationRun(
            workspace_id=dataset.workspace_id,
            dataset_id=dataset.id,
            bronze_table_id=bronze_table.id,
            source_snapshot_id=bronze_table.current_snapshot_id,
            status="PENDING",
            execution_key=exec_key,
            rules_snapshot=rules_snapshot,
            is_retry=is_retry,
            retry_count=retry_count,
            parent_run_id=parent_run_id,
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        started_at = datetime.now(timezone.utc)
        run.status = "RUNNING"
        run.started_at = started_at
        db.commit()

        try:
            engine_out = self._engine.execute_transformation(
                run_id=run.id,
                workspace_id=dataset.workspace_id,
                dataset_id=dataset.id,
                bronze_catalog=bronze_table.catalog_name,
                bronze_namespace=bronze_table.namespace,
                bronze_table_name=bronze_table.table_name,
                rules=rule_specs,
                schema_targets=payload.schema_targets,
                expected_columns=payload.expected_columns,
                strict_columns=payload.strict_columns,
                duplicate_check_keys=payload.duplicate_check_keys,
                persist_staging=persist_staging,
                max_rejected_collect=self._settings.transformation_rejected_db_limit,
            )
            exec_result: TransformationExecutionResult = engine_out[0]

            metric = TransformationMetric(
                transformation_run_id=run.id,
                workspace_id=dataset.workspace_id,
                dataset_id=dataset.id,
                input_records=exec_result.input_records,
                processed_records=exec_result.processed_records,
                rejected_records=exec_result.rejected_records,
                duplicates_detected=exec_result.duplicates_detected,
                duplicates_removed=exec_result.duplicates_removed,
                nulls_detected=exec_result.nulls_detected,
                type_conversion_failures=exec_result.type_conversion_failures,
                validation_failures=exec_result.validation_failures,
                warnings_count=exec_result.warnings_count,
                empty_rows_detected=exec_result.empty_rows_detected,
                duration_ms=exec_result.duration_ms,
                column_metrics=exec_result.column_metrics,
            )
            db.add(metric)

            if exec_result.rejected_items:
                rejected_models = [
                    RejectedRecordMetadata(
                        workspace_id=dataset.workspace_id,
                        dataset_id=dataset.id,
                        transformation_run_id=run.id,
                        bronze_record_id=item.bronze_record_id,
                        failed_column=item.failed_column,
                        failed_rule=item.failed_rule,
                        rejection_reason=item.rejection_reason,
                        original_record=item.original_record,
                        rejected_at=item.rejected_at,
                    )
                    for item in exec_result.rejected_items
                ]
                db.add_all(rejected_models)

            completed_at = datetime.now(timezone.utc)
            run.status = "COMPLETED"
            run.source_snapshot_id = exec_result.source_snapshot_id
            run.staged_valid_table = exec_result.staged_valid_table
            run.completed_at = completed_at
            run.duration_ms = _elapsed_ms(started_at, completed_at)
            run.error_message = None

            db.commit()
            loaded_run = self.get_run(db=db, run_id=run.id)
            return loaded_run, False, engine_out
        except Exception as exc:
            self._mark_run_failed(db=db, run_id=run.id, started_at=started_at, exc=exc)
            if isinstance(exc, AppError):
                raise
            if isinstance(exc, SQLAlchemyError):
                raise DatabaseUnavailableError(
                    "Failed to persist transformation metadata in PostgreSQL."
                ) from exc
            raise SparkProcessingError(
                "PySpark transformation failed unexpectedly.",
                code="transformation_failed",
                status_code=500,
            ) from exc

    def _mark_run_failed(
        self,
        *,
        db: Session,
        run_id: uuid.UUID,
        started_at: datetime,
        exc: Exception,
    ) -> None:
        """Roll back failed DB transaction and record FAILED run state."""
        try:
            db.rollback()
            run = db.get(TransformationRun, run_id)
            if run is None:
                return
            completed_at = datetime.now(timezone.utc)
            run.status = "FAILED"
            run.completed_at = completed_at
            run.duration_ms = _elapsed_ms(started_at, completed_at)
            run.error_message = _sanitize_error(exc)
            db.commit()
        except Exception as cleanup_exc:  # noqa: BLE001
            logger.warning("Failed updating FAILED state for run '%s': %s", run_id, cleanup_exc.__class__.__name__)

    def retry_run(
        self,
        *,
        db: Session,
        run_id: uuid.UUID,
    ) -> tuple[TransformationRun, bool]:
        """Retry an existing transformation run cleanly using its saved rules snapshot."""
        prev = self.get_run(db=db, run_id=run_id)
        if prev.status in {"PENDING", "RUNNING"}:
            raise BronzeProcessingConflictError(
                f"Transformation run '{run_id}' is currently {prev.status} and cannot be retried.",
                code="transformation_conflict",
            )

        snap = prev.rules_snapshot or {}
        inline_rules = [
            InlineTransformationRuleSchema(**r) for r in snap.get("rules", [])
        ]
        payload = TransformationExecuteRequest(
            rules=inline_rules,
            schema_targets=snap.get("schema_targets", {}),
            expected_columns=snap.get("expected_columns"),
            strict_columns=bool(snap.get("strict_columns", False)),
            duplicate_check_keys=snap.get("duplicate_check_keys"),
            reprocess=True,
        )
        run, idempotent, _ = self.execute_dataset_transformation(
            db=db,
            dataset_id=prev.dataset_id,
            payload=payload,
            persist_staging=True,
            is_retry=True,
            retry_count=prev.retry_count + 1,
            parent_run_id=prev.id,
        )
        return run, idempotent

    # ------------------------------------------------------------------
    # Queries & Previews
    # ------------------------------------------------------------------
    def list_runs(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        dataset_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
    ) -> tuple[list[TransformationRun], int, int]:
        """Return paginated transformation execution history."""
        filters = []
        if workspace_id is not None:
            filters.append(TransformationRun.workspace_id == workspace_id)
        if dataset_id is not None:
            filters.append(TransformationRun.dataset_id == dataset_id)
        if status and status.strip():
            filters.append(TransformationRun.status == status.strip().upper())

        count_stmt = select(func.count()).select_from(TransformationRun)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(TransformationRun)
            .where(*filters)
            .order_by(TransformationRun.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_run(self, *, db: Session, run_id: uuid.UUID) -> TransformationRun:
        """Return TransformationRun with metrics or raise 404."""
        run = db.scalar(
            select(TransformationRun)
            .options(joinedload(TransformationRun.metric))
            .where(TransformationRun.id == run_id)
        )
        if run is None:
            raise ResourceNotFoundError(
                f"Transformation run '{run_id}' was not found.",
                code="transformation_run_not_found",
            )
        return run

    def get_run_metrics(self, *, db: Session, run_id: uuid.UUID) -> TransformationMetric:
        """Return TransformationMetric for a run or raise 404."""
        run = self.get_run(db=db, run_id=run_id)
        if run.metric is None:
            raise ResourceNotFoundError(
                f"Metrics for transformation run '{run_id}' are not available yet.",
                code="transformation_metrics_not_found",
            )
        return run.metric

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
        """Return paginated rejected records scoped by run/dataset/workspace."""
        filters = []
        if workspace_id is not None:
            filters.append(RejectedRecordMetadata.workspace_id == workspace_id)
        if dataset_id is not None:
            filters.append(RejectedRecordMetadata.dataset_id == dataset_id)
        if run_id is not None:
            filters.append(RejectedRecordMetadata.transformation_run_id == run_id)

        count_stmt = select(func.count()).select_from(RejectedRecordMetadata)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(RejectedRecordMetadata)
            .where(*filters)
            .order_by(RejectedRecordMetadata.rejected_at.desc(), RejectedRecordMetadata.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def preview_run_output(
        self,
        *,
        db: Session,
        run_id: uuid.UUID,
        limit: int,
        offset: int = 0,
    ) -> tuple[str, list[str], list[dict[str, Any]], int]:
        """Return bounded preview rows from a transformation run's staged Iceberg output."""
        run = self.get_run(db=db, run_id=run_id)
        if not run.staged_valid_table:
            raise ResourceNotFoundError(
                f"Transformation run '{run_id}' has no previewable staged table.",
                code="transformation_output_missing",
            )
        cols, records, total = self._engine.preview_transformed_table(
            staged_table_name=run.staged_valid_table,
            limit=limit,
            offset=offset,
        )
        return run.staged_valid_table, cols, records, total


transformation_service = TransformationService()
