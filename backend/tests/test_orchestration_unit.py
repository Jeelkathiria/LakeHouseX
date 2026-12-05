"""Unit and failure-mode tests for Phase 6 Apache Airflow orchestration."""

from collections.abc import Generator
from typing import Any, Optional
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.v1.endpoints.orchestration import get_orchestration_service
from app.core.config import Settings, get_settings
from app.core.exceptions import AirflowUnavailableError
from app.db.session import get_db
from app.main import create_application
from app.models.data_source import DataSource
from app.models.dataset import Dataset
from app.models.workspace import Workspace
from app.services.orchestration_service import OrchestrationService


class FakeAirflowClient:
    """Controllable Airflow REST API client fake for unit & failure isolation tests."""

    def __init__(self) -> None:
        self.base_url = "http://localhost:8080"
        self.trigger_calls: list[dict[str, Any]] = []
        self.dag_state = "running"
        self.task_states = [
            {"task_id": "validate_bronze", "state": "success", "try_number": 1},
            {"task_id": "transform_silver", "state": "running", "try_number": 1},
        ]
        self.raise_on_trigger: Optional[Exception] = None
        self.raise_on_health: Optional[Exception] = None

    def get_health(self) -> dict[str, Any]:
        if self.raise_on_health is not None:
            raise self.raise_on_health
        return {"metadatabase": {"status": "healthy"}, "scheduler": {"status": "healthy"}}

    def unpause_dag(self, dag_id: str) -> dict[str, Any]:
        return {"dag_id": dag_id, "is_paused": False}

    def trigger_dag_run(self, *, dag_id: str, dag_run_id: str, conf: dict[str, Any]) -> dict[str, Any]:
        if self.raise_on_trigger is not None:
            raise self.raise_on_trigger
        self.trigger_calls.append({"dag_id": dag_id, "dag_run_id": dag_run_id, "conf": conf})
        return {"dag_id": dag_id, "dag_run_id": dag_run_id, "state": "queued"}

    def get_dag_run(self, *, dag_id: str, dag_run_id: str) -> dict[str, Any]:
        return {"dag_id": dag_id, "dag_run_id": dag_run_id, "state": self.dag_state}

    def list_task_instances(self, *, dag_id: str, dag_run_id: str) -> list[dict[str, Any]]:
        return self.task_states

    def get_task_log(self, *, dag_id: str, dag_run_id: str, task_id: str, try_number: int = 1) -> str:
        return f"[2026-12-05] Task {task_id} attempt {try_number} succeeded for {dag_run_id}"


def _build_client(
    *,
    db_session: Session,
    test_settings: Settings,
    service: OrchestrationService,
) -> Generator[TestClient, None, None]:
    app = create_application()

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_orchestration_service] = lambda: service
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _seed_ws_ds(db: Session) -> tuple[Workspace, Dataset]:
    ws = Workspace(name=f"orch-ws-{uuid.uuid4().hex[:6]}")
    db.add(ws)
    db.flush()
    src = DataSource(
        workspace_id=ws.id,
        name="Airflow Source",
        source_type="file_upload",
        connection_status="active",
    )
    db.add(src)
    db.flush()
    ds = Dataset(
        workspace_id=ws.id,
        source_id=src.id,
        name="Airflow Dataset",
        original_filename="af.csv",
        file_format="csv",
        file_size_bytes=20,
        storage_layer="raw",
        record_count=5,
        storage_bucket="lakehousex-raw",
        storage_object_key=f"workspaces/{ws.id}/af.csv",
        storage_location=f"s3://lakehousex-raw/workspaces/{ws.id}/af.csv",
        upload_status="completed",
        content_checksum="d" * 64,
        schema_metadata={},
    )
    db.add(ds)
    db.commit()
    return ws, ds


def test_orchestration_trigger_sync_tasks_logs_and_duplicate_prevention(
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Verify real status sync, task logs, active duplicate conflict, idempotency, and failures."""
    ws, ds = _seed_ws_ds(db_session)
    fake_af = FakeAirflowClient()
    svc = OrchestrationService(settings=test_settings, airflow_client=fake_af)  # type: ignore[arg-type]

    for tc in _build_client(db_session=db_session, test_settings=test_settings, service=svc):
        # 1. Health endpoint
        h = tc.get("/api/v1/orchestration/health")
        assert h.status_code == 200
        assert h.json()["status"] == "healthy"

        # 2. Trigger returns queued/running (NEVER prematurely completed)
        trig = tc.post(
            "/api/v1/orchestration/trigger",
            json={"workspace_id": str(ws.id), "dataset_id": str(ds.id)},
        )
        assert trig.status_code == 200
        run = trig.json()["run"]
        run_id = run["id"]
        assert run["status"] == "queued"
        assert len(fake_af.trigger_calls) == 1

        # 3. Duplicate active trigger returns 409 Conflict
        dup = tc.post(
            "/api/v1/orchestration/trigger",
            json={"workspace_id": str(ws.id), "dataset_id": str(ds.id)},
        )
        assert dup.status_code == 409

        # 4. Refresh sync reflects running/completed task states
        status_resp = tc.get(f"/api/v1/orchestration/runs/{run_id}")
        assert status_resp.status_code == 200
        assert status_resp.json()["status"] == "running"
        assert status_resp.json()["task_states"]["validate_bronze"] == "success"

        tasks_resp = tc.get(f"/api/v1/orchestration/runs/{run_id}/tasks")
        assert tasks_resp.status_code == 200
        assert len(tasks_resp.json()["tasks"]) == 2

        log_resp = tc.get(f"/api/v1/orchestration/runs/{run_id}/logs?task_id=validate_bronze")
        assert log_resp.status_code == 200
        assert "validate_bronze" in log_resp.json()["log_content"]

        # Complete via Airflow state & verify idempotent trigger reuse
        fake_af.dag_state = "success"
        fake_af.task_states = [
            {"task_id": "validate_bronze", "state": "success", "try_number": 1},
            {"task_id": "verify_gold", "state": "success", "try_number": 1},
        ]
        done_resp = tc.get(f"/api/v1/orchestration/runs/{run_id}")
        assert done_resp.json()["status"] == "completed"

        idem = tc.post(
            "/api/v1/orchestration/trigger",
            json={"workspace_id": str(ws.id), "dataset_id": str(ds.id)},
        )
        assert idem.status_code == 200
        assert idem.json()["idempotent_hit"] is True
        assert idem.json()["run"]["id"] == run_id

        # 5. Airflow unavailability returns 503 and marks run FAILED
        fake_af.raise_on_trigger = AirflowUnavailableError("Airflow offline")
        fail_trig = tc.post(
            "/api/v1/orchestration/trigger",
            json={"workspace_id": str(ws.id), "dataset_id": str(ds.id), "force_rerun": True},
        )
        assert fail_trig.status_code == 503
        failed_runs = tc.get(f"/api/v1/orchestration/runs?dataset_id={ds.id}&status=failed").json()
        assert failed_runs["pagination"]["total"] == 1
        assert failed_runs["items"][0]["failed_task"] == "airflow_trigger"
