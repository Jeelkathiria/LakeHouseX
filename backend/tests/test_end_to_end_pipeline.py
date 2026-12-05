"""Genuine End-to-End Integration Test across Phases 1–6.

Exercises live HTTP Uvicorn API + PostgreSQL + MinIO + Spark Connect +
Apache Iceberg (Bronze/Silver/Rejected/Gold) + Apache Airflow DAG execution.
"""

from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid

import httpx
import pytest
from sqlalchemy import delete, select

from app.bronze.iceberg_catalog import format_full_table_name
from app.bronze.spark_session import spark_session_manager
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.models.bronze_processing import BronzeProcessing
from app.models.bronze_table import BronzeTable
from app.models.dataset import Dataset
from app.models.gold_table import GoldTable
from app.models.gold_transformation import GoldTransformation
from app.models.ingestion_job import IngestionJob
from app.models.pipeline import Pipeline, PipelineRun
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


def _require_full_live_stack() -> None:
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
    # Require Airflow webserver on configured port
    af_host_port = settings.airflow_base_url.removeprefix("http://").removeprefix("https://").split("/")[0]
    ah, _, ap = af_host_port.partition(":")
    if not _is_tcp_reachable(ah, int(ap or 8080)):
        pytest.skip("Apache Airflow unreachable.")


def test_full_end_to_end_medallion_with_airflow(tmp_path: Path) -> None:
    """
    Execute complete LakeHouseX pipeline end-to-end:
    Upload CSV -> Bronze Iceberg -> Silver + Rejected Iceberg -> Gold Aggregations ->
    Trigger real Airflow DAG (`lakehousex_medallion_pipeline`) -> Verify tasks & logs ->
    Verify PostgreSQL, MinIO Parquet + metadata.json, snapshots, and idempotency.
    """
    _require_full_live_stack()
    settings = get_settings()
    storage = MinIOStorageService(settings)
    mc = storage._get_client()

    # Use port 8000 so lakehousex-airflow-scheduler calls http://host.docker.internal:8000
    port = 8000
    backend_dir = str(Path(__file__).resolve().parents[1])
    uvicorn_log = (tmp_path / "uvicorn_e2e.log").open("w", encoding="utf-8")
    uvicorn_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--app-dir",
            backend_dir,
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
        ],
        stdout=uvicorn_log,
        stderr=subprocess.STDOUT,
    )

    created_ws: list[uuid.UUID] = []
    drop_tables: list[str] = []
    drop_ns: list[str] = []
    raw_objs: list[tuple[str, str]] = []

    try:
        base_url = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base_url, timeout=180.0) as client:
            # Wait for Uvicorn startup
            for _ in range(30):
                try:
                    if client.get("/api/v1/health/database").status_code == 200:
                        break
                except Exception:
                    time.sleep(0.5)
            assert client.get("/api/v1/orchestration/health").json()["status"] == "healthy"

            # 1. Create an isolated workspace and upload real CSV containing edge cases
            run_tag = uuid.uuid4().hex[:8]
            ws_id = uuid.uuid4()
            SessionLocal = get_session_factory()
            with SessionLocal() as db:
                db.add(Workspace(id=ws_id, name=f"e2e-ws-{run_tag}", description="Isolated E2E test workspace"))
                db.commit()
            created_ws.append(ws_id)

            csv_payload = (
                "order_id,customer_name,email,order_date,product,amount,notes,extra_col\n"
                f"ORD-1,  Alice   ,ALICE@Example.com,2026-01-10,Widget,120.00,,{run_tag}\n"
                "ORD-2,José María,jose@example.org,02/15/2026,Widget,80.00,unicode_ok,e2\n"
                "ORD-2,José María,jose@example.org,2026-02-15,Widget,80.00,dup_order,e2\n"
                "ORD-3,東京User,tokyo@example.jp,2026-02-20,Gadget,50.00,unicode_2,e3\n"
                "ORD-BAD-EMAIL,BadEmail,bad-email,2026-02-21,Gadget,15.00,bad,e4\n"
                "ORD-BAD-DATE,BadDate,valid@example.com,2026-02-30,Widget,25.00,bad,e5\n"
                "ORD-BAD-NUM,BadNum,valid2@example.com,2026-02-22,Widget,not-num,bad,e6\n"
            ).encode("utf-8")

            up = client.post(
                "/api/v1/ingestion/upload",
                data={"workspace_id": str(ws_id), "dataset_name": f"E2E Orders {run_tag}"},
                files={"file": ("e2e_orders.csv", csv_payload, "text/csv")},
            )
            assert up.status_code == 201, up.text
            ds = up.json()["dataset"]
            ds_id = ds["id"]
            raw_objs.append((ds["storage_bucket"], ds["storage_object_key"]))

            # 2. Bronze processing
            b_resp = client.post(f"/api/v1/bronze/process/{ds_id}")
            assert b_resp.status_code == 200, b_resp.text
            bt = b_resp.json()["bronze_table"]
            drop_tables.append(format_full_table_name(bt["catalog_name"], bt["namespace"], bt["table_name"]))
            drop_ns.append(bt["namespace"])

            # 3-5. Configure rules & process Silver initially so Gold transformation can reference SilverTable ID
            silver_rules = [
                {"name": "trim_customer", "column_name": "customer_name", "transformation_type": "trim", "execution_order": 1},
                {"name": "fill_notes", "column_name": "notes", "transformation_type": "replace_null", "configuration": {"default_value": "empty_note"}, "execution_order": 2},
                {"name": "check_email", "column_name": "email", "transformation_type": "validate_email", "configuration": {"on_error": "reject"}, "execution_order": 3},
                {"name": "norm_date", "column_name": "order_date", "transformation_type": "normalize_date", "configuration": {"target_type": "date", "on_error": "reject"}, "execution_order": 4},
                {"name": "cast_amt", "column_name": "amount", "transformation_type": "cast_type", "configuration": {"target_type": "double", "on_error": "reject"}, "execution_order": 5},
                {"name": "dedup_ord", "column_name": "order_id", "transformation_type": "deduplicate", "configuration": {"business_keys": ["order_id"], "mode": "reject"}, "execution_order": 6},
            ]
            silver_cfg = {
                "rules": silver_rules,
                "expected_columns": ["order_id", "customer_name", "email", "order_date", "product", "amount", "optional_col"],
                "strict_columns": False,
                "reprocess": True,
            }
            s_resp = client.post(f"/api/v1/silver/process/{ds_id}", json=silver_cfg)
            assert s_resp.status_code == 200, s_resp.text
            st = s_resp.json()["silver_table"]
            drop_tables.append(format_full_table_name(st["catalog_name"], st["namespace"], st["table_name"]))
            if st.get("rejected_table_name"):
                drop_tables.append(st["rejected_table_name"])
            drop_ns.extend([st["namespace"], f"rejected_ws_{ws_id.hex}"])
            assert st["record_count"] == 3  # ORD-1, ORD-2 (first), ORD-3
            assert st["rejected_record_count"] == 4  # ORD-2 dup + bad email + bad date + bad num

            # 6. Configure Gold aggregation over Silver table
            gt_create = client.post(
                "/api/v1/gold/transformations",
                json={
                    "workspace_id": str(ws_id),
                    "name": "Product Revenue E2E",
                    "input_silver_table_ids": [st["id"]],
                    "grouping_columns": ["product"],
                    "aggregations": [
                        {"function": "count", "column": "*", "alias": "order_count"},
                        {"function": "sum", "column": "amount", "alias": "total_revenue"},
                        {"function": "avg", "column": "amount", "alias": "avg_order_value"},
                    ],
                    "derived_columns": [
                        {"name": "avg_rounded", "op": "round", "left": "avg_order_value", "scale": 2}
                    ],
                    "order_by": [{"column": "total_revenue", "direction": "desc"}],
                    "output_table_name": "product_revenue_e2e",
                },
            )
            assert gt_create.status_code == 201, gt_create.text
            gt_id = gt_create.json()["id"]

            # 8-9. Trigger REAL Apache Airflow DAG (`lakehousex_medallion_pipeline`)
            trig = client.post(
                "/api/v1/orchestration/trigger",
                json={
                    "workspace_id": str(ws_id),
                    "dataset_id": ds_id,
                    "silver_config": silver_cfg,
                    "gold_transformation_ids": [gt_id],
                    "reprocess_gold": True,
                },
            )
            assert trig.status_code == 200, trig.text
            run = trig.json()["run"]
            run_id = run["id"]
            assert run["status"] in {"queued", "running"}

            # Poll live run until Apache Airflow executes all 8 tasks
            final_run = run
            deadline = time.time() + 180
            while time.time() < deadline:
                poll = client.get(f"/api/v1/orchestration/runs/{run_id}?refresh=true")
                assert poll.status_code == 200
                final_run = poll.json()
                if final_run["status"] in {"completed", "failed"}:
                    break
                time.sleep(2.5)

            assert final_run["status"] == "completed", final_run
            assert final_run["records_processed"] == 3
            assert len(final_run["gold_table_ids"]) == 1
            for task_name in (
                "validate_bronze",
                "verify_bronze_metadata",
                "transform_silver",
                "verify_silver",
                "store_rejected_metrics",
                "build_gold",
                "verify_gold",
            ):
                assert final_run["task_states"].get(task_name) == "success", final_run["task_states"]

            # Fetch real task statuses & Airflow task logs via FastAPI
            tasks_res = client.get(f"/api/v1/orchestration/runs/{run_id}/tasks").json()
            assert len(tasks_res["tasks"]) >= 8
            log_res = client.get(f"/api/v1/orchestration/runs/{run_id}/logs?task_id=transform_silver")
            assert log_res.status_code == 200
            assert "transform_silver" in log_res.json()["log_content"]

            # 7 & 11. Verify Gold output records, Iceberg snapshots & MinIO files
            gtbl_id = final_run["gold_table_ids"][0]
            gtbl_detail = client.get(f"/api/v1/gold/tables/{gtbl_id}").json()
            drop_tables.append(format_full_table_name(gtbl_detail["catalog_name"], gtbl_detail["namespace"], gtbl_detail["table_name"]))
            drop_ns.append(gtbl_detail["namespace"])
            assert gtbl_detail["record_count"] == 2
            assert gtbl_detail["current_snapshot_id"] is not None

            g_prev = client.get(f"/api/v1/gold/tables/{gtbl_id}/preview?limit=10").json()
            by_prod = {r["product"]: r for r in g_prev["records"]}
            assert float(by_prod["Widget"]["total_revenue"]) == 200.0  # 120 + 80
            assert float(by_prod["Gadget"]["total_revenue"]) == 50.0

            # Verify MinIO Gold Iceberg Parquet + metadata.json
            g_prefix = f"{settings.iceberg_warehouse_prefix.strip('/')}/{gtbl_detail['namespace']}/{gtbl_detail['table_name']}/"
            g_objs = [o.object_name for o in mc.list_objects(settings.minio_bucket_lakehouse, prefix=g_prefix, recursive=True)]
            assert any(n.endswith(".parquet") for n in g_objs), g_objs
            assert any("metadata.json" in n for n in g_objs), g_objs

            # 12. Verify idempotency when re-triggering identical completed run
            idem_trig = client.post(
                "/api/v1/orchestration/trigger",
                json={
                    "workspace_id": str(ws_id),
                    "dataset_id": ds_id,
                    "silver_config": silver_cfg,
                    "gold_transformation_ids": [gt_id],
                },
            )
            assert idem_trig.status_code == 200
            assert idem_trig.json()["idempotent_hit"] is True
            assert idem_trig.json()["run"]["id"] == run_id

            # 10. Verify PostgreSQL PipelineRun persisted directly
            SessionLocal = get_session_factory()
            with SessionLocal() as db:
                db_run = db.scalar(select(PipelineRun).where(PipelineRun.id == uuid.UUID(run_id)))
                assert db_run is not None
                assert db_run.status == "completed"
                assert db_run.silver_table_id is not None
    finally:
        uvicorn_proc.terminate()
        try:
            uvicorn_proc.wait(timeout=10)
        except Exception:
            uvicorn_proc.kill()
        uvicorn_log.close()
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
                db.execute(delete(PipelineRun).where(PipelineRun.workspace_id.in_(created_ws)))
                db.execute(delete(Pipeline).where(Pipeline.workspace_id.in_(created_ws)))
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
