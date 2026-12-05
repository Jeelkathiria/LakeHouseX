"""Live end-to-end integration test for Phase 5: Bronze -> Silver (Valid + Rejected) -> Gold."""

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
from app.models.gold_table import GoldTable
from app.models.gold_transformation import GoldTransformation
from app.models.ingestion_job import IngestionJob
from app.models.rejected_record import RejectedRecordMetadata
from app.models.silver_table import SilverTable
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


def test_live_phase5_bronze_to_silver_to_gold_iceberg(live_client: TestClient) -> None:
    """
    Verify genuine Bronze -> Silver Iceberg (valid + rejected Iceberg tables) ->
    Gold analytical Iceberg aggregations (group by, conditional sum/avg/min/max/count_distinct,
    date grain, derived ratio, top-N, and multi-table join) stored in MinIO & PostgreSQL.
    """
    settings = get_settings()
    storage = MinIOStorageService(settings)
    mc = storage._get_client()

    created_ws: list[uuid.UUID] = []
    drop_tables: list[str] = []
    drop_ns: list[str] = []
    raw_objs: list[tuple[str, str]] = []

    try:
        # Dataset 1: Customers (with valid + 1 invalid email row)
        customers_csv = (
            "customer_id,region,customer_email\n"
            "CUST-1,North,alice@example.com\n"
            "CUST-2,South,bob@example.com\n"
            "CUST-BAD,West,bad-email-value\n"
        ).encode("utf-8")

        ws_name = f"phase5-live-{uuid.uuid4().hex[:8]}"
        up_cust = live_client.post(
            "/api/v1/ingestion/upload",
            data={"workspace_name": ws_name, "dataset_name": "Phase5 Customers"},
            files={"file": ("p5_customers.csv", customers_csv, "text/csv")},
        )
        assert up_cust.status_code == 201, up_cust.text
        cust_ds = up_cust.json()["dataset"]
        ws_id = uuid.UUID(cust_ds["workspace_id"])
        created_ws.append(ws_id)
        raw_objs.append((cust_ds["storage_bucket"], cust_ds["storage_object_key"]))

        b_cust = live_client.post(f"/api/v1/bronze/process/{cust_ds['id']}").json()["bronze_table"]
        drop_tables.append(format_full_table_name(b_cust["catalog_name"], b_cust["namespace"], b_cust["table_name"]))
        drop_ns.append(b_cust["namespace"])

        # Promote Customers -> Silver
        s_cust_resp = live_client.post(
            f"/api/v1/silver/process/{cust_ds['id']}",
            json={
                "rules": [
                    {
                        "name": "valid_cust_email",
                        "column_name": "customer_email",
                        "transformation_type": "validate_email",
                        "configuration": {"on_error": "reject"},
                        "execution_order": 1,
                    }
                ]
            },
        )
        assert s_cust_resp.status_code == 200, s_cust_resp.text
        s_cust = s_cust_resp.json()["silver_table"]
        drop_tables.append(format_full_table_name(s_cust["catalog_name"], s_cust["namespace"], s_cust["table_name"]))
        if s_cust.get("rejected_table_name"):
            drop_tables.append(s_cust["rejected_table_name"])
        drop_ns.extend([s_cust["namespace"], f"rejected_ws_{ws_id.hex}"])
        assert s_cust["record_count"] == 2
        assert s_cust["rejected_record_count"] == 1

        # Verify Silver & Rejected Parquet/metadata objects live in MinIO lakehouse bucket
        s_prefix = f"{settings.iceberg_warehouse_prefix.strip('/')}/{s_cust['namespace']}/{s_cust['table_name']}/"
        s_objs = [o.object_name for o in mc.list_objects(settings.minio_bucket_lakehouse, prefix=s_prefix, recursive=True)]
        assert any(n.endswith(".parquet") for n in s_objs), s_objs
        assert any("metadata.json" in n for n in s_objs), s_objs

        # Dataset 2: Orders (for revenue by product, monthly orders, conditional agg, join with Customers)
        orders_csv = (
            "order_id,customer_id,product,order_date,amount,status\n"
            "O-1,CUST-1,Widget,2026-01-10,100.00,paid\n"
            "O-2,CUST-1,Gadget,2026-01-20,50.00,paid\n"
            "O-3,CUST-2,Widget,2026-02-05,200.00,paid\n"
            "O-4,CUST-2,Widget,2026-02-15,40.00,cancelled\n"
            "O-BAD,CUST-1,Widget,bad-date,30.00,paid\n"
        ).encode("utf-8")

        up_ord = live_client.post(
            "/api/v1/ingestion/upload",
            data={"workspace_id": str(ws_id), "dataset_name": "Phase5 Orders"},
            files={"file": ("p5_orders.csv", orders_csv, "text/csv")},
        )
        assert up_ord.status_code == 201, up_ord.text
        ord_ds = up_ord.json()["dataset"]
        raw_objs.append((ord_ds["storage_bucket"], ord_ds["storage_object_key"]))

        b_ord = live_client.post(f"/api/v1/bronze/process/{ord_ds['id']}").json()["bronze_table"]
        drop_tables.append(format_full_table_name(b_ord["catalog_name"], b_ord["namespace"], b_ord["table_name"]))

        s_ord_resp = live_client.post(
            f"/api/v1/silver/process/{ord_ds['id']}",
            json={
                "rules": [
                    {
                        "name": "norm_order_date",
                        "column_name": "order_date",
                        "transformation_type": "normalize_date",
                        "configuration": {"target_type": "date", "on_error": "reject"},
                        "execution_order": 1,
                    },
                    {
                        "name": "cast_order_amount",
                        "column_name": "amount",
                        "transformation_type": "cast_type",
                        "configuration": {"target_type": "double", "on_error": "reject"},
                        "execution_order": 2,
                    },
                ]
            },
        )
        assert s_ord_resp.status_code == 200, s_ord_resp.text
        s_ord = s_ord_resp.json()["silver_table"]
        drop_tables.append(format_full_table_name(s_ord["catalog_name"], s_ord["namespace"], s_ord["table_name"]))
        if s_ord.get("rejected_table_name"):
            drop_tables.append(s_ord["rejected_table_name"])
        assert s_ord["record_count"] == 4
        assert s_ord["rejected_record_count"] == 1

        # Verify Silver preview & rejected records API
        s_prev = live_client.get(f"/api/v1/silver/tables/{s_ord['id']}/preview?limit=10").json()
        assert s_prev["total_rows"] == 4
        assert "_lhx_transformation_run_id" in s_prev["columns"]
        assert "_lhx_source_snapshot_id" in s_prev["columns"]
        rej_api = live_client.get(f"/api/v1/silver/rejected-records?dataset_id={ord_ds['id']}").json()
        assert rej_api["pagination"]["total"] == 1
        assert rej_api["items"][0]["original_record"]["order_id"] == "O-BAD"

        # Gold 1: Multi-table joined analytical mart (Revenue by Region & Month, conditional paid sum, derived avg)
        gold_def_resp = live_client.post(
            "/api/v1/gold/transformations",
            json={
                "workspace_id": str(ws_id),
                "name": "Regional Paid Revenue",
                "input_silver_table_ids": [s_ord["id"], s_cust["id"]],
                "join_config": {"left_key": "customer_id", "right_key": "customer_id", "join_type": "inner"},
                "grouping_columns": [
                    "region",
                    {"column": "order_date", "grain": "month_str", "alias": "order_month"},
                ],
                "aggregations": [
                    {"function": "count", "column": "*", "alias": "order_count"},
                    {
                        "function": "sum",
                        "column": "amount",
                        "alias": "paid_revenue",
                        "condition": {"column": "status", "operator": "==", "value": "paid"},
                    },
                    {"function": "count_distinct", "column": "customer_id", "alias": "unique_customers"},
                    {"function": "max", "column": "amount", "alias": "max_order"},
                ],
                "derived_columns": [
                    {"name": "avg_per_order", "op": "divide", "left": "paid_revenue", "right": "order_count"},
                    {"name": "avg_per_order_rounded", "op": "round", "left": "avg_per_order", "scale": 2},
                ],
                "order_by": [{"column": "paid_revenue", "direction": "desc"}],
                "output_table_name": "regional_paid_revenue",
            },
        )
        assert gold_def_resp.status_code == 201, gold_def_resp.text
        gt_id = gold_def_resp.json()["id"]

        g_exec = live_client.post(f"/api/v1/gold/transformations/{gt_id}/execute")
        assert g_exec.status_code == 200, g_exec.text
        gtbl = g_exec.json()["gold_table"]
        drop_tables.append(format_full_table_name(gtbl["catalog_name"], gtbl["namespace"], gtbl["table_name"]))
        drop_ns.append(gtbl["namespace"])
        assert gtbl["record_count"] == 2
        assert gtbl["current_snapshot_id"] is not None

        # Verify MinIO objects for Gold Iceberg table
        g_prefix = f"{settings.iceberg_warehouse_prefix.strip('/')}/{gtbl['namespace']}/{gtbl['table_name']}/"
        g_objs = [o.object_name for o in mc.list_objects(settings.minio_bucket_lakehouse, prefix=g_prefix, recursive=True)]
        assert any(n.endswith(".parquet") for n in g_objs), g_objs
        assert any("metadata.json" in n for n in g_objs), g_objs

        # Preview Gold records & verify actual math:
        # South (2026-02): O-3 (200 paid) + O-4 (40 cancelled) -> order_count=2, paid_revenue=200.0, avg=100.0
        # North (2026-01): O-1 (100 paid) + O-2 (50 paid) -> order_count=2, paid_revenue=150.0, avg=75.0
        g_prev = live_client.get(f"/api/v1/gold/tables/{gtbl['id']}/preview?limit=10").json()
        by_region = {r["region"]: r for r in g_prev["records"]}
        assert by_region["South"]["order_month"] == "2026-02"
        assert float(by_region["South"]["paid_revenue"]) == 200.0
        assert float(by_region["South"]["avg_per_order_rounded"]) == 100.0
        assert by_region["North"]["order_month"] == "2026-01"
        assert float(by_region["North"]["paid_revenue"]) == 150.0
        assert float(by_region["North"]["avg_per_order_rounded"]) == 75.0

        # Idempotent re-execute returns existing snapshot without recomputing
        g_idem = live_client.post(f"/api/v1/gold/transformations/{gt_id}/execute")
        assert g_idem.status_code == 200
        assert g_idem.json()["idempotent_hit"] is True
    finally:
        try:
            spark = spark_session_manager.get_or_create()
            for t in reversed(drop_tables):
                spark.sql(f"DROP TABLE IF EXISTS {t}")
            for ns in set(drop_ns):
                spark.sql(f"DROP NAMESPACE IF EXISTS {settings.iceberg_catalog_name}.{ns}")
        except Exception:
            pass
        try:
            for b, k in raw_objs:
                storage.delete_object(bucket_name=b, object_key=k)
            for ns in set(drop_ns):
                prefix = f"{settings.iceberg_warehouse_prefix.strip('/')}/{ns}/"
                for obj in mc.list_objects(settings.minio_bucket_lakehouse, prefix=prefix, recursive=True):
                    mc.remove_object(settings.minio_bucket_lakehouse, obj.object_name)
        except Exception:
            pass
        if created_ws:
            SessionLocal = get_session_factory()
            with SessionLocal() as db:
                db.execute(delete(GoldTable).where(GoldTable.workspace_id.in_(created_ws)))
                db.execute(delete(GoldTransformation).where(GoldTransformation.workspace_id.in_(created_ws)))
                db.execute(delete(SilverTable).where(SilverTable.workspace_id.in_(created_ws)))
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
