"""Unit and failure-mode tests for Phase 4 transformation engine, rules API, and orchestration."""

from collections.abc import Generator
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.api.v1.endpoints.transformations import get_transformation_service
from app.core.config import Settings, get_settings
from app.core.exceptions import SparkProcessingError
from app.db.session import get_db
from app.main import create_application
from app.models.bronze_table import BronzeTable
from app.models.data_source import DataSource
from app.models.dataset import Dataset
from app.models.workspace import Workspace
from app.services.transformation_service import TransformationService
from app.transformations.engine import RejectedRecordPayload, TransformationExecutionResult
from app.transformations.rule_types import (
    TransformationRuleSpec,
    compute_execution_key,
    normalize_target_type,
)


class FakeTransformationEngine:
    """Controllable fake Spark TransformationEngine for isolated API & failure tests."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.raise_on_execute: Optional[Exception] = None
        self.preview_rows: list[dict[str, Any]] = [
            {
                "id": 1,
                "email": "alice@example.com",
                "_lhx_record_id": "rec-1",
            }
        ]

    def execute_transformation(
        self,
        *,
        run_id: uuid.UUID,
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        bronze_catalog: str,
        bronze_namespace: str,
        bronze_table_name: str,
        rules: list[TransformationRuleSpec],
        schema_targets: Optional[dict[str, Any]] = None,
        expected_columns: Optional[list[str]] = None,
        strict_columns: bool = False,
        duplicate_check_keys: Optional[list[str]] = None,
        persist_staging: bool = True,
        max_rejected_collect: int = 5000,
    ) -> tuple[TransformationExecutionResult, None, None]:
        self.calls.append({"run_id": run_id, "rules": [r.name for r in rules]})
        if self.raise_on_execute is not None:
            raise self.raise_on_execute

        result = TransformationExecutionResult(
            run_id=run_id,
            source_snapshot_id="123456789",
            input_records=3,
            processed_records=2,
            rejected_records=1,
            duplicates_detected=1,
            duplicates_removed=0,
            nulls_detected=1,
            type_conversion_failures=1,
            validation_failures=1,
            warnings_count=0,
            empty_rows_detected=0,
            duration_ms=42,
            column_metrics={"nulls_per_column": {"email": 0}, "reconciliation": {"balanced": True}},
            output_schema_json={"type": "struct", "fields": []},
            staged_valid_table=f"{bronze_catalog}.lhx_transform_staging.stage_{run_id.hex}",
            rejected_items=[
                RejectedRecordPayload(
                    bronze_record_id="rec-bad-1",
                    failed_column="email",
                    failed_rule="validate_email",
                    rejection_reason="Invalid email address in column 'email'",
                    original_record={"id": "3", "email": "not-an-email"},
                    rejected_at=datetime.now(timezone.utc),
                )
            ],
        )
        return result, None, None

    def preview_transformed_table(
        self,
        *,
        staged_table_name: str,
        limit: int,
        offset: int = 0,
    ) -> tuple[list[str], list[dict[str, Any]], int]:
        sliced = self.preview_rows[offset : offset + limit]
        cols = list(self.preview_rows[0].keys()) if self.preview_rows else []
        return cols, sliced, len(self.preview_rows)


def _create_client(
    *,
    db_session: Session,
    test_settings: Settings,
    service: TransformationService,
) -> Generator[TestClient, None, None]:
    application = create_application()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    application.dependency_overrides[get_db] = _override_db
    application.dependency_overrides[get_settings] = lambda: test_settings
    application.dependency_overrides[get_transformation_service] = lambda: service
    with TestClient(application) as tc:
        yield tc
    application.dependency_overrides.clear()


def _seed_bronze(db: Session) -> tuple[Workspace, Dataset, BronzeTable]:
    ws = Workspace(name=f"tr-ws-{uuid.uuid4().hex[:6]}")
    db.add(ws)
    db.flush()
    src = DataSource(
        workspace_id=ws.id,
        name="Seed Source",
        source_type="file_upload",
        connection_status="active",
    )
    db.add(src)
    db.flush()
    ds = Dataset(
        workspace_id=ws.id,
        source_id=src.id,
        name="Seed Dataset",
        original_filename="seed.csv",
        file_format="csv",
        file_size_bytes=100,
        storage_layer="raw",
        record_count=3,
        storage_bucket="lakehousex-raw",
        storage_object_key=f"workspaces/{ws.id}/seed.csv",
        storage_location=f"s3://lakehousex-raw/workspaces/{ws.id}/seed.csv",
        upload_status="completed",
        content_checksum="b" * 64,
        schema_metadata={},
    )
    db.add(ds)
    db.flush()
    bt = BronzeTable(
        workspace_id=ws.id,
        dataset_id=ds.id,
        table_name=f"seed_{ds.id.hex[:8]}",
        namespace=f"bronze_ws_{ws.id.hex}",
        catalog_name="lhx_bronze",
        warehouse_location="s3://lakehousex-lakehouse/warehouse",
        iceberg_format_version=2,
        current_snapshot_id="999000111",
        schema_json={},
        record_count=3,
    )
    db.add(bt)
    db.commit()
    return ws, ds, bt


def test_target_type_normalization_and_execution_key() -> None:
    """Verify target types normalize safely and execution keys remain deterministic."""
    assert normalize_target_type("Integer") == "int"
    assert normalize_target_type("Long") == "bigint"
    assert normalize_target_type("JSON/Object") == "json"
    assert normalize_target_type("DateTime") == "timestamp"
    with pytest.raises(ValueError):
        normalize_target_type("arbitrary_invalid_type")

    ws_id, ds_id = uuid.uuid4(), uuid.uuid4()
    rules = [
        TransformationRuleSpec(
            rule_id="r2", name="b", transformation_type="trim", column_name="email", execution_order=2
        ),
        TransformationRuleSpec(
            rule_id="r1", name="a", transformation_type="validate_email", column_name="email", execution_order=1
        ),
    ]
    k1 = compute_execution_key(
        workspace_id=ws_id,
        dataset_id=ds_id,
        bronze_snapshot_id="snap1",
        schema_targets={"amount": "decimal"},
        rules=rules,
        duplicate_policy="retain",
    )
    k2 = compute_execution_key(
        workspace_id=ws_id,
        dataset_id=ds_id,
        bronze_snapshot_id="snap1",
        schema_targets={"amount": "decimal"},
        rules=list(reversed(rules)),
        duplicate_policy="retain",
    )
    assert k1 == k2


def test_transformation_rules_crud_and_execution_lifecycle(
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Verify rule CRUD, execute, metrics, rejected records, idempotency, retry, and failure."""
    ws, ds, _ = _seed_bronze(db_session)
    fake_engine = FakeTransformationEngine()
    svc = TransformationService(settings=test_settings, engine=fake_engine)  # type: ignore[arg-type]

    for tc in _create_client(db_session=db_session, test_settings=test_settings, service=svc):
        # 1. Create persisted rules in specific execution_order
        r1 = tc.post(
            "/api/v1/transformations/rules",
            json={
                "workspace_id": str(ws.id),
                "dataset_id": str(ds.id),
                "name": "trim_email",
                "column_name": "email",
                "transformation_type": "trim",
                "execution_order": 1,
            },
        )
        assert r1.status_code == 201
        rule_id = r1.json()["id"]

        r2 = tc.post(
            "/api/v1/transformations/rules",
            json={
                "workspace_id": str(ws.id),
                "dataset_id": str(ds.id),
                "name": "check_email",
                "column_name": "email",
                "transformation_type": "validate_email",
                "execution_order": 2,
            },
        )
        assert r2.status_code == 201

        rules_list = tc.get(f"/api/v1/transformations/rules?dataset_id={ds.id}").json()
        assert rules_list["pagination"]["total"] == 2
        assert [item["name"] for item in rules_list["items"]] == ["trim_email", "check_email"]

        # Update rule execution order & enabled toggle
        patch_resp = tc.patch(
            f"/api/v1/transformations/rules/{rule_id}",
            json={"execution_order": 0},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["execution_order"] == 0

        # 2. Execute transformation using persisted rules
        exec_resp = tc.post(
            f"/api/v1/transformations/execute/{ds.id}",
            json={"schema_targets": {"id": "integer"}},
        )
        assert exec_resp.status_code == 200
        body = exec_resp.json()
        assert body["idempotent_hit"] is False
        run_id = body["run"]["id"]
        assert body["run"]["status"] == "COMPLETED"
        assert len(fake_engine.calls) == 1
        assert fake_engine.calls[0]["rules"] == ["trim_email", "check_email"]

        # 3. Idempotent repeat call does not invoke Spark again
        idem_resp = tc.post(
            f"/api/v1/transformations/execute/{ds.id}",
            json={"schema_targets": {"id": "integer"}},
        )
        assert idem_resp.status_code == 200
        assert idem_resp.json()["idempotent_hit"] is True
        assert idem_resp.json()["run"]["id"] == run_id
        assert len(fake_engine.calls) == 1

        # 4. Inspect metrics, rejected records, preview, list, detail
        m_resp = tc.get(f"/api/v1/transformations/{run_id}/metrics")
        assert m_resp.status_code == 200
        assert m_resp.json()["input_records"] == 3
        assert m_resp.json()["processed_records"] == 2
        assert m_resp.json()["rejected_records"] == 1

        rej_resp = tc.get(f"/api/v1/transformations/{run_id}/rejected-records")
        assert rej_resp.status_code == 200
        assert rej_resp.json()["pagination"]["total"] == 1
        assert rej_resp.json()["items"][0]["original_record"]["email"] == "not-an-email"

        prev_resp = tc.get(f"/api/v1/transformations/{run_id}/preview")
        assert prev_resp.status_code == 200
        assert prev_resp.json()["returned_rows"] == 1

        # 5. Retry creates a new run referencing parent_run_id
        retry_resp = tc.post(f"/api/v1/transformations/{run_id}/retry")
        assert retry_resp.status_code == 200
        retry_run = retry_resp.json()["run"]
        assert retry_run["is_retry"] is True
        assert retry_run["retry_count"] == 1
        assert retry_run["parent_run_id"] == run_id

        # 6. Spark failure persists FAILED status safely
        fake_engine.raise_on_execute = SparkProcessingError("Executor lost")
        fail_resp = tc.post(
            f"/api/v1/transformations/execute/{ds.id}",
            json={"reprocess": True},
        )
        assert fail_resp.status_code == 500
        failed_list = tc.get(f"/api/v1/transformations?dataset_id={ds.id}&status=FAILED").json()
        assert failed_list["pagination"]["total"] == 1
        assert "Executor lost" in failed_list["items"][0]["error_message"]

        # 7. Delete rule cleanly
        del_resp = tc.delete(f"/api/v1/transformations/rules/{rule_id}")
        assert del_resp.status_code == 204
        assert tc.get(f"/api/v1/transformations/rules?dataset_id={ds.id}").json()["pagination"]["total"] == 1
