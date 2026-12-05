"""Phase 6 Apache Airflow orchestration service managing DAG triggers and run tracking."""

from datetime import datetime, timezone
import hashlib
import json
import logging
import math
from typing import Any, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AirflowUnavailableError,
    AppError,
    BronzeProcessingConflictError,
    ResourceNotFoundError,
)
from app.models.dataset import Dataset
from app.models.pipeline import Pipeline, PipelineRun
from app.models.workspace import Workspace
from app.schemas.orchestration import (
    AirflowTaskStatusItem,
    OrchestrationSyncRequest,
    OrchestrationTriggerRequest,
    PipelineCreateRequest,
)
from app.services.airflow_client import AirflowAPIClient

logger = logging.getLogger(__name__)


def _compute_orchestration_key(payload: OrchestrationTriggerRequest, dag_id: str, pipeline_id: uuid.UUID) -> str:
    canonical = {
        "workspace_id": str(payload.workspace_id),
        "dataset_id": str(payload.dataset_id),
        "pipeline_id": str(pipeline_id),
        "dag_id": dag_id,
        "silver_config": payload.silver_config,
        "gold_transformation_ids": sorted(str(g) for g in payload.gold_transformation_ids),
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _map_airflow_state(airflow_state: Optional[str]) -> str:
    state = (airflow_state or "").strip().lower()
    if state == "success":
        return "completed"
    if state in {"failed", "upstream_failed"}:
        return "failed"
    if state in {"queued", "scheduled"}:
        return "queued"
    if state == "running":
        return "running"
    return state or "queued"


def _elapsed_ms(start: Optional[datetime], end: datetime) -> Optional[int]:
    if start is None:
        return None
    s = start if start.tzinfo else start.replace(tzinfo=timezone.utc)
    e = end if end.tzinfo else end.replace(tzinfo=timezone.utc)
    return max(0, int((e - s).total_seconds() * 1000))


class OrchestrationService:
    """Coordinates LakeHouseX pipeline definitions with live Apache Airflow DAG executions."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        airflow_client: Optional[AirflowAPIClient] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._airflow = airflow_client or AirflowAPIClient(settings=self._settings)

    def get_airflow_health(self) -> dict[str, Any]:
        """Check live Airflow webserver, metadatabase, and scheduler health."""
        data = self._airflow.get_health()
        meta = (data.get("metadatabase") or {}).get("status")
        sched = (data.get("scheduler") or {}).get("status")
        overall = "healthy" if meta == "healthy" and sched == "healthy" else "degraded"
        return {
            "status": overall,
            "airflow_base_url": self._airflow.base_url,
            "metadatabase_status": meta,
            "scheduler_status": sched,
        }

    # ------------------------------------------------------------------
    # Pipeline Definitions
    # ------------------------------------------------------------------
    def create_pipeline(
        self,
        *,
        db: Session,
        payload: PipelineCreateRequest,
    ) -> Pipeline:
        """Create a reusable LakeHouseX pipeline definition."""
        ws = db.get(Workspace, payload.workspace_id)
        if ws is None:
            raise ResourceNotFoundError(
                f"Workspace '{payload.workspace_id}' was not found.",
                code="workspace_not_found",
            )
        pipeline = Pipeline(
            workspace_id=payload.workspace_id,
            name=payload.name.strip(),
            description=payload.description,
            schedule=payload.schedule,
            configuration=payload.configuration,
            is_active=payload.is_active,
        )
        try:
            db.add(pipeline)
            db.commit()
            db.refresh(pipeline)
            return pipeline
        except IntegrityError as exc:
            db.rollback()
            raise BronzeProcessingConflictError(
                f"Pipeline '{payload.name}' already exists in workspace.",
                code="duplicate_pipeline",
            ) from exc

    def list_pipelines(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
    ) -> tuple[list[Pipeline], int, int]:
        """List registered pipelines."""
        filters = []
        if workspace_id is not None:
            filters.append(Pipeline.workspace_id == workspace_id)

        count_stmt = select(func.count()).select_from(Pipeline)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(Pipeline)
            .where(*filters)
            .order_by(Pipeline.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def _resolve_or_create_pipeline(
        self,
        *,
        db: Session,
        workspace_id: uuid.UUID,
        dataset: Dataset,
        pipeline_id: Optional[uuid.UUID],
        pipeline_name: Optional[str],
        dag_id: str,
    ) -> Pipeline:
        if pipeline_id is not None:
            pipeline = db.get(Pipeline, pipeline_id)
            if pipeline is None or pipeline.workspace_id != workspace_id:
                raise ResourceNotFoundError(
                    f"Pipeline '{pipeline_id}' was not found in workspace.",
                    code="pipeline_not_found",
                )
            return pipeline

        target_name = (pipeline_name or f"medallion_{dataset.name}").strip()[:150]
        existing = db.scalar(
            select(Pipeline).where(
                Pipeline.workspace_id == workspace_id,
                Pipeline.name == target_name,
            )
        )
        if existing is not None:
            return existing

        pipeline = Pipeline(
            workspace_id=workspace_id,
            name=target_name,
            description=f"Airflow medallion orchestration for dataset '{dataset.name}'",
            configuration={"dag_id": dag_id, "dataset_id": str(dataset.id)},
            is_active=True,
        )
        db.add(pipeline)
        db.flush()
        return pipeline

    # ------------------------------------------------------------------
    # Trigger, Status Sync & Logs
    # ------------------------------------------------------------------
    def trigger_dag_execution(
        self,
        *,
        db: Session,
        payload: OrchestrationTriggerRequest,
    ) -> tuple[PipelineRun, bool]:
        """
        Trigger a real Apache Airflow DAG run and persist `PipelineRun` tracking.

        Never marks status as `completed` on trigger; prevents duplicate active or
        identical completed runs unless `force_rerun=True`.
        """
        ws = db.get(Workspace, payload.workspace_id)
        if ws is None:
            raise ResourceNotFoundError(
                f"Workspace '{payload.workspace_id}' was not found.",
                code="workspace_not_found",
            )

        dataset = db.get(Dataset, payload.dataset_id)
        if dataset is None or dataset.workspace_id != payload.workspace_id:
            raise ResourceNotFoundError(
                f"Dataset '{payload.dataset_id}' was not found in workspace '{payload.workspace_id}'.",
                code="dataset_not_found",
            )

        dag_id = (payload.dag_id or self._settings.airflow_dag_id).strip()
        pipeline = self._resolve_or_create_pipeline(
            db=db,
            workspace_id=payload.workspace_id,
            dataset=dataset,
            pipeline_id=payload.pipeline_id,
            pipeline_name=payload.pipeline_name,
            dag_id=dag_id,
        )
        exec_key = _compute_orchestration_key(payload, dag_id, pipeline.id)

        existing_runs = list(
            db.scalars(
                select(PipelineRun)
                .where(
                    PipelineRun.pipeline_id == pipeline.id,
                    PipelineRun.dataset_id == dataset.id,
                    PipelineRun.airflow_dag_id == dag_id,
                )
                .order_by(PipelineRun.created_at.desc())
            ).all()
        )
        for existing in existing_runs:
            if existing.status in {"pending", "queued", "running"}:
                raise BronzeProcessingConflictError(
                    f"Pipeline run '{existing.id}' for DAG '{dag_id}' is already '{existing.status}'.",
                    code="duplicate_pipeline_trigger",
                )

        if not payload.force_rerun:
            idem = next(
                (r for r in existing_runs if r.execution_key == exec_key and r.status == "completed"),
                None,
            )
            if idem is not None:
                return idem, True

        started_at = datetime.now(timezone.utc)
        run = PipelineRun(
            pipeline_id=pipeline.id,
            workspace_id=payload.workspace_id,
            dataset_id=dataset.id,
            airflow_dag_id=dag_id,
            trigger_source=payload.trigger_source,
            execution_key=exec_key,
            status="queued",
            started_at=started_at,
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        dag_run_id = f"lhx_{run.id.hex}"
        conf = {
            "workspace_id": str(payload.workspace_id),
            "dataset_id": str(payload.dataset_id),
            "pipeline_id": str(pipeline.id),
            "pipeline_run_id": str(run.id),
            "silver_config": payload.silver_config,
            "gold_transformation_ids": [str(g) for g in payload.gold_transformation_ids],
            "reprocess_bronze": payload.reprocess_bronze,
            "reprocess_gold": payload.reprocess_gold,
        }

        try:
            self._airflow.unpause_dag(dag_id)
            dag_run = self._airflow.trigger_dag_run(
                dag_id=dag_id,
                dag_run_id=dag_run_id,
                conf=conf,
            )
            run.airflow_dag_run_id = str(dag_run.get("dag_run_id") or dag_run_id)
            # Only reflect Airflow's actual queued/running state, never premature completed
            mapped_state = _map_airflow_state(dag_run.get("state"))
            run.status = "running" if mapped_state == "running" else "queued"
            db.commit()
            db.refresh(run)
            return run, False
        except Exception as exc:
            db.rollback()
            failed_run = db.get(PipelineRun, run.id)
            if failed_run is not None:
                now = datetime.now(timezone.utc)
                failed_run.status = "failed"
                failed_run.failed_task = "airflow_trigger"
                failed_run.error_message = str(exc)[:1000]
                failed_run.error_summary = str(exc)[:1000]
                failed_run.completed_at = now
                failed_run.duration_ms = _elapsed_ms(failed_run.started_at, now)
                db.commit()
            if isinstance(exc, AppError):
                raise
            raise AirflowUnavailableError(
                "Failed to trigger Apache Airflow DAG run."
            ) from exc

    def sync_run_with_airflow(self, *, db: Session, run: PipelineRun) -> PipelineRun:
        """Poll Airflow REST API for real DAG & task states if the run is not yet terminal."""
        if (
            run.status in {"completed", "failed"}
            or not run.airflow_dag_id
            or not run.airflow_dag_run_id
        ):
            return run

        try:
            dag_run = self._airflow.get_dag_run(
                dag_id=run.airflow_dag_id,
                dag_run_id=run.airflow_dag_run_id,
            )
            tasks = self._airflow.list_task_instances(
                dag_id=run.airflow_dag_id,
                dag_run_id=run.airflow_dag_run_id,
            )
        except AirflowUnavailableError:
            return run

        task_states: dict[str, str] = {}
        failed_task: Optional[str] = None
        for t in tasks:
            tid = str(t.get("task_id"))
            tstate = str(t.get("state") or "unknown")
            task_states[tid] = tstate
            if tstate in {"failed", "upstream_failed"} and failed_task is None:
                failed_task = tid

        mapped = _map_airflow_state(dag_run.get("state"))
        run.status = mapped
        run.task_states = task_states
        if failed_task:
            run.failed_task = failed_task
            run.error_summary = f"Airflow task '{failed_task}' ended in state '{task_states[failed_task]}'."
            run.error_message = run.error_summary

        if mapped in {"completed", "failed"} and run.completed_at is None:
            now = datetime.now(timezone.utc)
            run.completed_at = now
            run.duration_ms = _elapsed_ms(run.started_at, now)

        db.commit()
        db.refresh(run)
        return run

    def sync_from_dag_callback(
        self,
        *,
        db: Session,
        run_id: uuid.UUID,
        payload: OrchestrationSyncRequest,
    ) -> PipelineRun:
        """Persist final table IDs, metrics, and task states sent by DAG completion task."""
        run = db.get(PipelineRun, run_id)
        if run is None:
            raise ResourceNotFoundError(
                f"Pipeline run '{run_id}' was not found.",
                code="pipeline_run_not_found",
            )

        now = datetime.now(timezone.utc)
        run.status = _map_airflow_state(payload.status)
        if payload.bronze_table_id is not None:
            run.bronze_table_id = payload.bronze_table_id
        if payload.silver_table_id is not None:
            run.silver_table_id = payload.silver_table_id
        if payload.gold_table_ids:
            run.gold_table_ids = payload.gold_table_ids
        run.records_processed = payload.records_processed
        run.failed_task = payload.failed_task
        run.error_summary = payload.error_summary
        if payload.error_summary:
            run.error_message = payload.error_summary
        if payload.task_states:
            run.task_states = payload.task_states
        if run.status in {"completed", "failed"}:
            run.completed_at = now
            run.duration_ms = _elapsed_ms(run.started_at, now)

        db.commit()
        db.refresh(run)
        return run

    def list_runs(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        workspace_id: Optional[uuid.UUID] = None,
        dataset_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
    ) -> tuple[list[PipelineRun], int, int]:
        """List pipeline execution runs with optional filters."""
        filters = []
        if workspace_id is not None:
            filters.append(PipelineRun.workspace_id == workspace_id)
        if dataset_id is not None:
            filters.append(PipelineRun.dataset_id == dataset_id)
        if status and status.strip():
            filters.append(PipelineRun.status == status.strip().lower())

        count_stmt = select(func.count()).select_from(PipelineRun)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(PipelineRun)
            .where(*filters)
            .order_by(PipelineRun.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_run(
        self,
        *,
        db: Session,
        run_id: uuid.UUID,
        refresh: bool = True,
    ) -> PipelineRun:
        """Fetch a PipelineRun and optionally refresh live Airflow state."""
        run = db.get(PipelineRun, run_id)
        if run is None:
            raise ResourceNotFoundError(
                f"Pipeline run '{run_id}' was not found.",
                code="pipeline_run_not_found",
            )
        if refresh:
            return self.sync_run_with_airflow(db=db, run=run)
        return run

    def get_run_tasks(
        self,
        *,
        db: Session,
        run_id: uuid.UUID,
    ) -> tuple[PipelineRun, list[AirflowTaskStatusItem]]:
        """Retrieve per-task statuses from Airflow REST API for a pipeline run."""
        run = self.get_run(db=db, run_id=run_id, refresh=False)
        if not run.airflow_dag_id or not run.airflow_dag_run_id:
            return run, []
        raw_tasks = self._airflow.list_task_instances(
            dag_id=run.airflow_dag_id,
            dag_run_id=run.airflow_dag_run_id,
        )
        items = [
            AirflowTaskStatusItem(
                task_id=str(t.get("task_id")),
                state=t.get("state"),
                try_number=int(t.get("try_number") or 1),
                start_date=t.get("start_date"),
                end_date=t.get("end_date"),
                duration=t.get("duration"),
            )
            for t in raw_tasks
        ]
        return run, items

    def get_run_task_log(
        self,
        *,
        db: Session,
        run_id: uuid.UUID,
        task_id: str,
        try_number: int = 1,
    ) -> tuple[PipelineRun, str]:
        """Retrieve real Airflow execution logs for a specific task in a run."""
        run = self.get_run(db=db, run_id=run_id, refresh=False)
        if not run.airflow_dag_id or not run.airflow_dag_run_id:
            raise ResourceNotFoundError(
                f"Pipeline run '{run_id}' is not linked to an Airflow DAG run.",
                code="airflow_dag_run_missing",
            )
        log_text = self._airflow.get_task_log(
            dag_id=run.airflow_dag_id,
            dag_run_id=run.airflow_dag_run_id,
            task_id=task_id,
            try_number=try_number,
        )
        return run, log_text


orchestration_service = OrchestrationService()
