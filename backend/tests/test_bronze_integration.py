"""Live end-to-end integration tests for Phase 3 Bronze Data Lakehouse.

Tests the full real pipeline against:
- FastAPI application & endpoints
- Live PostgreSQL database (metadata + Iceberg JdbcCatalog)
- Live MinIO object storage (`lakehousex-raw` and `lakehousex-lakehouse` buckets)
- Live Apache Spark 4.0 + Apache Iceberg 1.12.0 S3FileIO
"""

from collections.abc import Generator
import json
import socket
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, select

from app.bronze.iceberg_catalog import format_full_table_name
from app.bronze.spark_session import spark_session_manager
from app.core.config import get_settings
from app.db.session import get_session_factory
from app.main import create_application
from app.models.bronze_processing import BronzeProcessing
from app.models.bronze_table import BronzeTable
from app.models.dataset import Dataset
from app.models.ingestion_job import IngestionJob
from app.models.workspace import Workspace
from app.services.storage_service import MinIOStorageService


def _is_tcp_reachable(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


def _require_live_stack() -> None:
    """Skip only if required live services are intentionally offline."""
    settings = get_settings()
    if not settings.sqlalchemy_database_uri:
        pytest.skip("PostgreSQL DATABASE_URL is not configured.")
    if not settings.minio_access_key or not settings.minio_secret_key:
        pytest.skip("MinIO credentials are not configured.")

    minio_host, _, minio_port = settings.minio_endpoint.partition(":")
    if not _is_tcp_reachable(minio_host, int(minio_port or 9000)):
        pytest.skip(f"MinIO is not reachable at {settings.minio_endpoint}.")

    if settings.spark_connect_url and settings.spark_connect_url.startswith("sc://"):
        sc_host_port = settings.spark_connect_url.removeprefix("sc://").split("/")[0]
        sc_host, _, sc_port = sc_host_port.partition(":")
        if not _is_tcp_reachable(sc_host, int(sc_port or 15002)):
            pytest.skip(f"Spark Connect is not reachable at {settings.spark_connect_url}.")


@pytest.fixture
def live_client() -> Generator[TestClient, None, None]:
    _require_live_stack()
    app = create_application()
    with TestClient(app) as tc:
        yield tc


def _cleanup_live_artifacts(
    *,
    workspace_ids: list[uuid.UUID],
    iceberg_tables: list[str],
    iceberg_namespaces: list[str],
    raw_objects: list[tuple[str, str]],
) -> None:
    """Remove test artifacts from Iceberg, MinIO, and PostgreSQL after test completion."""
    settings = get_settings()
    try:
        spark = spark_session_manager.get_or_create()
        for tbl in iceberg_tables:
            spark.sql(f"DROP TABLE IF EXISTS {tbl}")
        for ns in iceberg_namespaces:
            spark.sql(f"DROP NAMESPACE IF EXISTS {settings.iceberg_catalog_name}.{ns}")
    except Exception:
        pass

    try:
        storage = MinIOStorageService(settings)
        mc = storage._get_client()
        for bucket, key in raw_objects:
            storage.delete_object(bucket_name=bucket, object_key=key)
        for ns in iceberg_namespaces:
            prefix = f"{settings.iceberg_warehouse_prefix.strip('/')}/{ns}/"
            for obj in mc.list_objects(settings.minio_bucket_lakehouse, prefix=prefix, recursive=True):
                mc.remove_object(settings.minio_bucket_lakehouse, obj.object_name)
    except Exception:
        pass

    if workspace_ids:
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            db.execute(delete(BronzeProcessing).where(BronzeProcessing.workspace_id.in_(workspace_ids)))
            db.execute(delete(BronzeTable).where(BronzeTable.workspace_id.in_(workspace_ids)))
            db.execute(delete(IngestionJob).where(IngestionJob.workspace_id.in_(workspace_ids)))
            db.execute(delete(Dataset).where(Dataset.workspace_id.in_(workspace_ids)))
            db.execute(delete(Workspace).where(Workspace.id.in_(workspace_ids)))
            db.commit()


def test_live_bronze_csv_json_ndjson_end_to_end(live_client: TestClient) -> None:
    """
    Verify live CSV, JSON (including nulls/duplicates), and NDJSON ingestion -> Spark ->
    Iceberg v2 tables in MinIO -> snapshot history -> idempotency -> bounded preview.
    """
    settings = get_settings()
    storage = MinIOStorageService(settings)
    mc = storage._get_client()

    created_workspaces: list[uuid.UUID] = []
    created_tables: list[str] = []
    created_namespaces: list[str] = []
    created_raw_objects: list[tuple[str, str]] = []

    try:
        # 1. Upload & process CSV preserving duplicate business rows and null values
        csv_bytes = (
            b"order_id,customer_name,amount,notes\n"
            b"1001,Alice,49.95,first\n"
            b"1001,Alice,49.95,first\n"
            b"1002,Bob,,missing amount preserved\n"
        )
        ws_name = f"live-bronze-ws-{uuid.uuid4().hex[:8]}"
        up_csv = live_client.post(
            "/api/v1/ingestion/upload",
            data={"workspace_name": ws_name, "dataset_name": "Bronze Orders CSV"},
            files={"file": ("bronze_orders.csv", csv_bytes, "text/csv")},
        )
        assert up_csv.status_code == 201, up_csv.text
        csv_ds = up_csv.json()["dataset"]
        ws_id = uuid.UUID(csv_ds["workspace_id"])
        created_workspaces.append(ws_id)
        created_raw_objects.append((csv_ds["storage_bucket"], csv_ds["storage_object_key"]))

        proc_csv = live_client.post(f"/api/v1/bronze/process/{csv_ds['id']}")
        assert proc_csv.status_code == 200, proc_csv.text
        body_csv = proc_csv.json()
        assert body_csv["idempotent_hit"] is False
        assert body_csv["processing"]["status"] == "COMPLETED"
        assert body_csv["processing"]["records_read"] == 3
        assert body_csv["processing"]["records_written"] == 3
        assert body_csv["processing"]["snapshot_id"] is not None

        tbl_csv = body_csv["bronze_table"]
        full_csv = format_full_table_name(tbl_csv["catalog_name"], tbl_csv["namespace"], tbl_csv["table_name"])
        created_tables.append(full_csv)
        created_namespaces.append(tbl_csv["namespace"])
        assert tbl_csv["iceberg_format_version"] == 2
        assert tbl_csv["record_count"] == 3

        # Verify Parquet data files and Iceberg metadata exist in MinIO lakehouse bucket
        warehouse_prefix = (
            f"{settings.iceberg_warehouse_prefix.strip('/')}/"
            f"{tbl_csv['namespace']}/{tbl_csv['table_name']}/"
        )
        lakehouse_objs = list(
            mc.list_objects(settings.minio_bucket_lakehouse, prefix=warehouse_prefix, recursive=True)
        )
        obj_names = [o.object_name for o in lakehouse_objs]
        assert any(name.endswith(".parquet") for name in obj_names), obj_names
        assert any("metadata.json" in name for name in obj_names), obj_names

        # Preview verifies duplicate rows + NULL preserved + _lhx_* metadata populated
        prev_csv = live_client.get(f"/api/v1/bronze/tables/{tbl_csv['id']}/preview?limit=10")
        assert prev_csv.status_code == 200
        prev_data = prev_csv.json()
        assert prev_data["total_rows"] == 3
        assert prev_data["returned_rows"] == 3
        assert "_lhx_record_id" in prev_data["columns"]
        assert "_lhx_source_checksum" in prev_data["columns"]
        amounts = [r["amount"] for r in prev_data["records"]]
        assert amounts.count("49.95") == 2
        assert None in amounts

        # Idempotent call returns same COMPLETED run without writing extra rows
        idem_csv = live_client.post(f"/api/v1/bronze/process/{csv_ds['id']}")
        assert idem_csv.status_code == 200
        assert idem_csv.json()["idempotent_hit"] is True
        assert idem_csv.json()["processing"]["id"] == body_csv["processing"]["id"]
        assert idem_csv.json()["bronze_table"]["record_count"] == 3

        # Explicit reprocess=True appends safely and generates a NEW Iceberg snapshot
        reproc_csv = live_client.post(
            f"/api/v1/bronze/process/{csv_ds['id']}",
            json={"reprocess": True},
        )
        assert reproc_csv.status_code == 200
        assert reproc_csv.json()["idempotent_hit"] is False
        assert reproc_csv.json()["bronze_table"]["record_count"] == 6
        assert (
            reproc_csv.json()["bronze_table"]["current_snapshot_id"]
            != tbl_csv["current_snapshot_id"]
        )

        # 2. Upload & process nested JSON array into the SAME workspace
        json_payload = json.dumps(
            [
                {"event_id": "e1", "user": {"id": 10, "tier": "pro"}, "tags": ["a", "b"]},
                {"event_id": "e2", "user": {"id": 11, "tier": None}, "tags": []},
            ]
        ).encode("utf-8")
        up_json = live_client.post(
            "/api/v1/ingestion/upload",
            data={"workspace_id": str(ws_id), "dataset_name": "Bronze Events JSON"},
            files={"file": ("events.json", json_payload, "application/json")},
        )
        assert up_json.status_code == 201, up_json.text
        json_ds = up_json.json()["dataset"]
        created_raw_objects.append((json_ds["storage_bucket"], json_ds["storage_object_key"]))

        proc_json = live_client.post(f"/api/v1/bronze/process/{json_ds['id']}")
        assert proc_json.status_code == 200, proc_json.text
        tbl_json = proc_json.json()["bronze_table"]
        created_tables.append(
            format_full_table_name(tbl_json["catalog_name"], tbl_json["namespace"], tbl_json["table_name"])
        )
        assert tbl_json["record_count"] == 2
        prev_json = live_client.get(f"/api/v1/bronze/tables/{tbl_json['id']}/preview?limit=10").json()
        by_event = {r["event_id"]: r for r in prev_json["records"]}
        assert by_event["e1"]["user"]["tier"] == "pro"
        assert by_event["e1"]["tags"] == ["a", "b"]
        assert by_event["e2"]["user"]["tier"] is None

        # 3. Upload & process NDJSON into the SAME workspace
        ndjson_payload = (
            b'{"metric": "cpu", "value": 0.42}\n'
            b'{"metric": "mem", "value": 0.81}\n'
        )
        up_ndjson = live_client.post(
            "/api/v1/ingestion/upload",
            data={"workspace_id": str(ws_id), "dataset_name": "Bronze Metrics NDJSON"},
            files={"file": ("metrics.ndjson", ndjson_payload, "application/x-ndjson")},
        )
        assert up_ndjson.status_code == 201, up_ndjson.text
        ndjson_ds = up_ndjson.json()["dataset"]
        created_raw_objects.append((ndjson_ds["storage_bucket"], ndjson_ds["storage_object_key"]))

        proc_ndjson = live_client.post(f"/api/v1/bronze/process/{ndjson_ds['id']}")
        assert proc_ndjson.status_code == 200, proc_ndjson.text
        tbl_ndjson = proc_ndjson.json()["bronze_table"]
        created_tables.append(
            format_full_table_name(tbl_ndjson["catalog_name"], tbl_ndjson["namespace"], tbl_ndjson["table_name"])
        )
        assert tbl_ndjson["record_count"] == 2

        # Verify PostgreSQL metadata matches across tables list
        list_resp = live_client.get(f"/api/v1/bronze/tables?workspace_id={ws_id}")
        assert list_resp.status_code == 200
        assert list_resp.json()["pagination"]["total"] == 3

        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            db_tables = list(
                db.scalars(select(BronzeTable).where(BronzeTable.workspace_id == ws_id)).all()
            )
            assert len(db_tables) == 3
    finally:
        _cleanup_live_artifacts(
            workspace_ids=created_workspaces,
            iceberg_tables=created_tables,
            iceberg_namespaces=created_namespaces,
            raw_objects=created_raw_objects,
        )
