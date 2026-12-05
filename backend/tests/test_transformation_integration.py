"""Live Spark + Iceberg + PostgreSQL + MinIO integration test for Phase 4."""

from collections.abc import Generator
import socket
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from app.bronze.iceberg_catalog import format_full_table_name
from app.bronze.spark_session import spark_session_manager
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.main import create_application
from app.models.bronze_processing import BronzeProcessing
from app.models.bronze_table import BronzeTable
from app.models.dataset import Dataset
from app.models.ingestion_job import IngestionJob
from app.models.rejected_record import RejectedRecordMetadata
from app.models.transformation_metric import TransformationMetric
from app.models.transformation_rule import TransformationRule
from app.models.transformation_run import TransformationRun
from app.models.workspace import Workspace
from app.services.storage_service import MinIOStorageService


def _is_tcp_reachable(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


def _require_live_stack() -> None:
    settings = get_settings()
    if not settings.sqlalchemy_database_uri or not settings.minio_access_key:
        pytest.skip("PostgreSQL / MinIO not configured.")
    mh, _, mp = settings.minio_endpoint.partition(":")
    if not _is_tcp_reachable(mh, int(mp or 9000)):
        pytest.skip("MinIO unreachable.")
    if settings.spark_connect_url and settings.spark_connect_url.startswith("sc://"):
        sh, _, sp = settings.spark_connect_url.removeprefix("sc://").split("/")[0].partition(":")
        if not _is_tcp_reachable(sh, int(sp or 15002)):
            pytest.skip("Spark Connect unreachable.")


@pytest.fixture
def live_client() -> Generator[TestClient, None, None]:
    _require_live_stack()
    app = create_application()
    with TestClient(app) as tc:
        yield tc


def test_live_phase4_spark_transformation_pipeline(live_client: TestClient) -> None:
    """
    Verify live Bronze Iceberg -> PySpark transformation engine covering:
    trim, null replacement, safe type conversion, multi-format date normalization,
    email validation, numeric range check, Unicode preservation, duplicate handling,
    rejected record preservation, reconciled metrics, idempotency, and preview.
    """
    settings = get_settings()
    storage = MinIOStorageService(settings)
    mc = storage._get_client()

    created_ws: list[uuid.UUID] = []
    drop_tables: list[str] = []
    drop_ns: list[str] = []
    raw_objs: list[tuple[str, str]] = []

    try:
        csv_payload = (
            "customer_key,full_name,email,signup_date,amount,extra_note\n"
            "C-1,  Alice   ,ALICE@Example.com,2026-01-15,120.50,vip\n"
            "C-2,José María,jose@example.org,02/20/2026,45.00,\n"
            "C-2,José María,jose@example.org,2026-02-20,45.00,dup_row\n"
            "C-3,BadEmail,not-an-email,2026-03-01,10.00,bad_email\n"
            "C-4,BadDate,valid@example.com,2026-02-30,25.00,bad_date\n"
            "C-5,BadRange,range@example.com,2026-03-05,-5.00,negative_amount\n"
            "C-6,BadNum,num@example.com,2026-03-06,abc,non_numeric\n"
        ).encode("utf-8")

        ws_name = f"phase4-live-{uuid.uuid4().hex[:8]}"
        up = live_client.post(
            "/api/v1/ingestion/upload",
            data={"workspace_name": ws_name, "dataset_name": "Phase4 Customers"},
            files={"file": ("phase4_customers.csv", csv_payload, "text/csv")},
        )
        assert up.status_code == 201, up.text
        ds = up.json()["dataset"]
        ws_id = uuid.UUID(ds["workspace_id"])
        created_ws.append(ws_id)
        raw_objs.append((ds["storage_bucket"], ds["storage_object_key"]))

        bronze_resp = live_client.post(f"/api/v1/bronze/process/{ds['id']}")
        assert bronze_resp.status_code == 200, bronze_resp.text
        bt = bronze_resp.json()["bronze_table"]
        drop_tables.append(format_full_table_name(bt["catalog_name"], bt["namespace"], bt["table_name"]))
        drop_ns.append(bt["namespace"])

        # Execute Phase 4 Transformation Engine against live Bronze Iceberg table
        transform_req = {
            "rules": [
                {
                    "name": "trim_full_name",
                    "column_name": "full_name",
                    "transformation_type": "trim",
                    "execution_order": 1,
                },
                {
                    "name": "fill_missing_note",
                    "column_name": "extra_note",
                    "transformation_type": "replace_null",
                    "configuration": {"default_value": "none"},
                    "execution_order": 2,
                },
                {
                    "name": "valid_email",
                    "column_name": "email",
                    "transformation_type": "validate_email",
                    "configuration": {"on_error": "reject"},
                    "execution_order": 3,
                },
                {
                    "name": "norm_signup_date",
                    "column_name": "signup_date",
                    "transformation_type": "normalize_date",
                    "configuration": {"target_type": "date", "on_error": "reject"},
                    "execution_order": 4,
                },
                {
                    "name": "cast_amount",
                    "column_name": "amount",
                    "transformation_type": "cast_type",
                    "configuration": {"target_type": "decimal", "on_error": "reject"},
                    "execution_order": 5,
                },
                {
                    "name": "positive_amount",
                    "column_name": "amount",
                    "transformation_type": "validate_range",
                    "configuration": {"min_value": 0.0, "on_error": "reject"},
                    "execution_order": 6,
                },
                {
                    "name": "dedup_customer_key",
                    "column_name": "customer_key",
                    "transformation_type": "deduplicate",
                    "configuration": {"business_keys": ["customer_key"], "mode": "reject"},
                    "execution_order": 7,
                },
            ],
            "expected_columns": ["customer_key", "full_name", "email", "signup_date", "amount", "optional_missing_col"],
            "strict_columns": False,
        }

        tr_resp = live_client.post(f"/api/v1/transformations/execute/{ds['id']}", json=transform_req)
        assert tr_resp.status_code == 200, tr_resp.text
        tr_body = tr_resp.json()
        assert tr_body["idempotent_hit"] is False
        run = tr_body["run"]
        run_id = run["id"]
        assert run["status"] == "COMPLETED"
        if run.get("staged_valid_table"):
            drop_tables.append(run["staged_valid_table"])

        metrics = run["metric"]
        # 7 input rows:
        # C-1 valid (1), C-2 first copy valid (1), C-2 dup rejected (1),
        # C-3 bad email rejected (1), C-4 bad date rejected (1),
        # C-5 range < 0 rejected (1), C-6 non-numeric amount rejected (1)
        assert metrics["input_records"] == 7
        assert metrics["processed_records"] == 2
        assert metrics["rejected_records"] == 5
        assert metrics["duplicates_detected"] == 1
        assert metrics["duplicates_removed"] == 0
        assert metrics["column_metrics"]["reconciliation"]["balanced"] is True
        assert metrics["column_metrics"]["missing_columns"] == ["optional_missing_col"]

        # Verify rejected records preserve exact original values and failure reasons
        rej_resp = live_client.get(f"/api/v1/transformations/{run_id}/rejected-records?page_size=20")
        assert rej_resp.status_code == 200
        rej_items = rej_resp.json()["items"]
        assert len(rej_items) == 5
        by_key = {item["original_record"]["customer_key"]: item for item in rej_items}
        assert by_key["C-3"]["failed_column"] == "email"
        assert by_key["C-4"]["original_record"]["signup_date"] == "2026-02-30"
        assert by_key["C-5"]["original_record"]["amount"] == "-5.00"
        assert by_key["C-6"]["original_record"]["amount"] == "abc"
        assert "Duplicate" in by_key["C-2"]["rejection_reason"]

        # Verify transformed valid preview rows (trimmed, lowercased email, filled null, Unicode preserved)
        prev_resp = live_client.get(f"/api/v1/transformations/{run_id}/preview?limit=10")
        assert prev_resp.status_code == 200
        prev_data = prev_resp.json()
        assert prev_data["total_rows"] == 2
        valid_by_key = {r["customer_key"]: r for r in prev_data["records"]}
        assert valid_by_key["C-1"]["full_name"] == "Alice"
        assert valid_by_key["C-1"]["email"] == "alice@example.com"
        assert valid_by_key["C-2"]["full_name"] == "José María"
        assert valid_by_key["C-2"]["extra_note"] == "none"

        # Idempotent repeat call
        idem_resp = live_client.post(f"/api/v1/transformations/execute/{ds['id']}", json=transform_req)
        assert idem_resp.status_code == 200
        assert idem_resp.json()["idempotent_hit"] is True
        assert idem_resp.json()["run"]["id"] == run_id
    finally:
        try:
            spark = spark_session_manager.get_or_create()
            for t in reversed(drop_tables):
                spark.sql(f"DROP TABLE IF EXISTS {t}")
            for ns in drop_ns:
                spark.sql(f"DROP NAMESPACE IF EXISTS {settings.iceberg_catalog_name}.{ns}")
        except Exception:
            pass
        try:
            for b, k in raw_objs:
                storage.delete_object(bucket_name=b, object_key=k)
            for ns in drop_ns:
                prefix = f"{settings.iceberg_warehouse_prefix.strip('/')}/{ns}/"
                for obj in mc.list_objects(settings.minio_bucket_lakehouse, prefix=prefix, recursive=True):
                    mc.remove_object(settings.minio_bucket_lakehouse, obj.object_name)
        except Exception:
            pass
        if created_ws:
            SessionLocal = get_session_factory()
            with SessionLocal() as db:
                db.execute(delete(RejectedRecordMetadata).where(RejectedRecordMetadata.workspace_id.in_(created_ws)))
                db.execute(delete(TransformationMetric).where(TransformationMetric.workspace_id.in_(created_ws)))
                db.execute(delete(TransformationRun).where(TransformationRun.workspace_id.in_(created_ws)))
                db.execute(delete(TransformationRule).where(TransformationRule.workspace_id.in_(created_ws)))
                db.execute(delete(BronzeProcessing).where(BronzeProcessing.workspace_id.in_(created_ws)))
                db.execute(delete(BronzeTable).where(BronzeTable.workspace_id.in_(created_ws)))
                db.execute(delete(IngestionJob).where(IngestionJob.workspace_id.in_(created_ws)))
                db.execute(delete(Dataset).where(Dataset.workspace_id.in_(created_ws)))
                db.execute(delete(Workspace).where(Workspace.id.in_(created_ws)))
                db.commit()
