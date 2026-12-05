"""Unit and failure-mode tests for Phase 5 Silver & Gold Lakehouse services and APIs."""

from collections.abc import Generator
from datetime import datetime, timezone
from typing import Any, Optional
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.api.v1.endpoints.gold import get_gold_orchestrator
from app.api.v1.endpoints.silver import get_silver_orchestrator
from app.core.config import Settings, get_settings
from app.core.exceptions import FileValidationError, SparkProcessingError
from app.db.session import get_db
from app.lakehouse.gold_engine import GoldExecutionOutcome, _validate_ident
from app.lakehouse.silver_service import SilverWriteOutcome
from app.main import create_application
from app.models.bronze_table import BronzeTable
from app.models.data_source import DataSource
from app.models.dataset import Dataset
from app.models.silver_table import SilverTable
from app.models.transformation_run import TransformationRun
from app.models.workspace import Workspace
from app.services.gold_service import GoldOrchestratorService
from app.services.silver_service import SilverOrchestratorService
from app.services.transformation_service import TransformationService
from app.transformations.engine import RejectedRecordPayload, TransformationExecutionResult


class _FakePhase4Engine:
    def execute_transformation(self, *, run_id: uuid.UUID, bronze_catalog: str, **kwargs: Any):
        res = TransformationExecutionResult(
            run_id=run_id,
            source_snapshot_id="snap-bronze-1",
            input_records=4,
            processed_records=3,
            rejected_records=1,
            duplicates_detected=0,
            duplicates_removed=0,
            nulls_detected=0,
            type_conversion_failures=0,
            validation_failures=1,
            warnings_count=0,
            empty_rows_detected=0,
            duration_ms=25,
            column_metrics={},
            output_schema_json={"type": "struct", "fields": []},
            staged_valid_table=None,
            rejected_items=[
                RejectedRecordPayload(
                    bronze_record_id="b-bad-1",
                    failed_column="amount",
                    failed_rule="positive_amount",
                    rejection_reason="Numeric range check failed",
                    original_record={"order_id": "99", "amount": "-10"},
                    rejected_at=datetime.now(timezone.utc),
                )
            ],
        )
        return res, object(), object()


class _FakeSilverSpark:
    def __init__(self) -> None:
        self.write_calls = 0
        self.raise_on_write: Optional[Exception] = None
        self.preview_rows: list[dict[str, Any]] = [
            {"order_id": 1, "amount": 50.0, "_lhx_record_id": "s-1"}
        ]

    def write_silver_and_rejected(
        self,
        *,
        catalog_name: str,
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        dataset_name: str,
        silver_namespace: Optional[str] = None,
        silver_table_name: Optional[str] = None,
        **kwargs: Any,
    ) -> SilverWriteOutcome:
        if self.raise_on_write is not None:
            raise self.raise_on_write
        self.write_calls += 1
        s_ns = silver_namespace or f"silver_ws_{workspace_id.hex}"
        s_tbl = silver_table_name or f"silver_ds_{dataset_id.hex[:8]}"
        return SilverWriteOutcome(
            catalog_name=catalog_name,
            silver_namespace=s_ns,
            silver_table_name=s_tbl,
            silver_full_table_name=f"{catalog_name}.{s_ns}.{s_tbl}",
            silver_snapshot_id=f"silver-snap-{self.write_calls}",
            silver_record_count=3,
            silver_schema_json={"type": "struct", "fields": [{"name": "order_id", "type": "int"}]},
            rejected_full_table_name=f"{catalog_name}.rejected_ws_{workspace_id.hex}.rejected_{dataset_id.hex[:8]}",
            rejected_snapshot_id="rej-snap-1",
            rejected_record_count=1,
        )

    def preview_iceberg_table(self, **kwargs: Any):
        return list(self.preview_rows[0].keys()), self.preview_rows, len(self.preview_rows)


class _FakeGoldSpark:
    def __init__(self) -> None:
        self.calls = 0
        self.raise_on_exec: Optional[Exception] = None

    def execute_gold_transformation(
        self,
        *,
        catalog_name: str,
        workspace_id: uuid.UUID,
        output_table_name: str,
        **kwargs: Any,
    ) -> GoldExecutionOutcome:
        if self.raise_on_exec is not None:
            raise self.raise_on_exec
        self.calls += 1
        return GoldExecutionOutcome(
            catalog_name=catalog_name,
            namespace=f"gold_ws_{workspace_id.hex}",
            table_name=output_table_name,
            full_table_name=f"{catalog_name}.gold_ws_{workspace_id.hex}.{output_table_name}",
            current_snapshot_id=f"gold-snap-{self.calls}",
            record_count=2,
            schema_json={"type": "struct", "fields": [{"name": "total_revenue", "type": "double"}]},
        )


def _build_client(
    *,
    db_session: Session,
    test_settings: Settings,
    silver_orch: SilverOrchestratorService,
    gold_orch: GoldOrchestratorService,
) -> Generator[TestClient, None, None]:
    app = create_application()

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_silver_orchestrator] = lambda: silver_orch
    app.dependency_overrides[get_gold_orchestrator] = lambda: gold_orch
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()


def _seed_dataset_and_bronze(db: Session) -> tuple[Workspace, Dataset, BronzeTable]:
    ws = Workspace(name=f"p5-ws-{uuid.uuid4().hex[:6]}")
    db.add(ws)
    db.flush()
    src = DataSource(
        workspace_id=ws.id,
        name="Orders Raw",
        source_type="file_upload",
        connection_status="active",
    )
    db.add(src)
    db.flush()
    ds = Dataset(
        workspace_id=ws.id,
        source_id=src.id,
        name="Orders Dataset",
        original_filename="orders.csv",
        file_format="csv",
        file_size_bytes=50,
        storage_layer="raw",
        record_count=4,
        storage_bucket="lakehousex-raw",
        storage_object_key=f"workspaces/{ws.id}/orders.csv",
        storage_location=f"s3://lakehousex-raw/workspaces/{ws.id}/orders.csv",
        upload_status="completed",
        content_checksum="c" * 64,
        schema_metadata={},
    )
    db.add(ds)
    db.flush()
    bt = BronzeTable(
        workspace_id=ws.id,
        dataset_id=ds.id,
        table_name=f"orders_{ds.id.hex[:8]}",
        namespace=f"bronze_ws_{ws.id.hex}",
        catalog_name="lhx_bronze",
        warehouse_location="s3://lakehousex-lakehouse/warehouse",
        iceberg_format_version=2,
        current_snapshot_id="bronze-snap-1",
        schema_json={},
        record_count=4,
    )
    db.add(bt)
    db.commit()
    return ws, ds, bt


def test_gold_identifier_sql_injection_guard() -> None:
    """Verify Gold expression validator blocks unsafe SQL or invalid identifiers."""
    assert _validate_ident("total_revenue") == "total_revenue"
    with pytest.raises(FileValidationError):
        _validate_ident("revenue; DROP TABLE orders--")
    with pytest.raises(FileValidationError):
        _validate_ident("1invalid")


def test_silver_and_gold_api_workflow_idempotency_and_failures(
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Verify Silver process/list/detail/preview/rejected + Gold config/execute/preview/failures."""
    ws, ds, _ = _seed_dataset_and_bronze(db_session)
    tr_svc = TransformationService(
        settings=test_settings,
        engine=_FakePhase4Engine(),  # type: ignore[arg-type]
    )
    silver_spark = _FakeSilverSpark()
    silver_orch = SilverOrchestratorService(
        settings=test_settings,
        transform_service=tr_svc,
        silver_spark=silver_spark,  # type: ignore[arg-type]
    )
    gold_spark = _FakeGoldSpark()
    gold_orch = GoldOrchestratorService(
        settings=test_settings,
        gold_spark=gold_spark,  # type: ignore[arg-type]
        preview_spark=silver_spark,  # type: ignore[arg-type]
    )

    for tc in _build_client(
        db_session=db_session,
        test_settings=test_settings,
        silver_orch=silver_orch,
        gold_orch=gold_orch,
    ):
        # 1. Process dataset into Silver & Rejected Iceberg tables
        s_resp = tc.post(f"/api/v1/silver/process/{ds.id}")
        assert s_resp.status_code == 200
        s_body = s_resp.json()
        assert s_body["idempotent_hit"] is False
        silver_id = s_body["silver_table"]["id"]
        assert s_body["silver_table"]["record_count"] == 3
        assert s_body["silver_table"]["rejected_record_count"] == 1

        # Idempotent repeat call
        s_idem = tc.post(f"/api/v1/silver/process/{ds.id}")
        assert s_idem.status_code == 200
        assert s_idem.json()["idempotent_hit"] is True
        assert silver_spark.write_calls == 1

        # List, detail, preview, rejected-records endpoints
        assert tc.get(f"/api/v1/silver/tables?workspace_id={ws.id}").json()["pagination"]["total"] == 1
        assert tc.get(f"/api/v1/silver/tables/{silver_id}").status_code == 200
        assert tc.get(f"/api/v1/silver/tables/{silver_id}/preview").json()["returned_rows"] == 1
        assert tc.get(f"/api/v1/silver/rejected-records?dataset_id={ds.id}").json()["pagination"]["total"] == 1

        # 2. Configure & execute Gold transformation
        g_create = tc.post(
            "/api/v1/gold/transformations",
            json={
                "workspace_id": str(ws.id),
                "name": "Revenue Summary",
                "input_silver_table_ids": [silver_id],
                "grouping_columns": ["product_id"],
                "aggregations": [{"function": "sum", "column": "amount", "alias": "total_revenue"}],
                "output_table_name": "revenue_summary",
            },
        )
        assert g_create.status_code == 201
        gt_id = g_create.json()["id"]

        # Duplicate name blocked cleanly (409)
        dup_gt = tc.post(
            "/api/v1/gold/transformations",
            json={
                "workspace_id": str(ws.id),
                "name": "Revenue Summary",
                "input_silver_table_ids": [silver_id],
                "output_table_name": "revenue_summary_2",
            },
        )
        assert dup_gt.status_code == 409

        g_exec = tc.post(f"/api/v1/gold/transformations/{gt_id}/execute")
        assert g_exec.status_code == 200
        assert g_exec.json()["idempotent_hit"] is False
        gold_table_id = g_exec.json()["gold_table"]["id"]
        assert gold_spark.calls == 1

        # Idempotent Gold re-execute
        g_idem = tc.post(f"/api/v1/gold/transformations/{gt_id}/execute")
        assert g_idem.status_code == 200
        assert g_idem.json()["idempotent_hit"] is True
        assert gold_spark.calls == 1

        # Gold list, detail, preview
        assert tc.get(f"/api/v1/gold/transformations?workspace_id={ws.id}").json()["pagination"]["total"] == 1
        assert tc.get(f"/api/v1/gold/tables?workspace_id={ws.id}").json()["pagination"]["total"] == 1
        assert tc.get(f"/api/v1/gold/tables/{gold_table_id}").status_code == 200
        assert tc.get(f"/api/v1/gold/tables/{gold_table_id}/preview").status_code == 200

        # Spark failure during Gold execute propagates clean 500
        gold_spark.raise_on_exec = SparkProcessingError("Gold Iceberg commit failed")
        fail_g = tc.post(f"/api/v1/gold/transformations/{gt_id}/execute", json={"reprocess": True})
        assert fail_g.status_code == 500
