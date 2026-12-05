"""Unit and failure-mode tests for Phase 3 Bronze Lakehouse components and API."""

from collections.abc import Generator
from pathlib import Path
from typing import Any, Optional
import uuid

from fastapi.testclient import TestClient
from minio.error import S3Error
import pytest
from pyspark.sql.types import LongType, StringType, StructField, StructType, TimestampType
from sqlalchemy.orm import Session

from app.api.v1.endpoints.bronze import get_bronze_orchestrator
from app.api.v1.endpoints.ingestion import get_storage_service
from app.bronze.bronze_service import BronzeExecutionResult
from app.bronze.bronze_writer import BronzeWriteOutcome
from app.bronze.iceberg_catalog import build_iceberg_catalog_configs
from app.bronze.processing_utils import (
    BRONZE_RESERVED_COLUMNS,
    build_bronze_table_name,
    build_workspace_namespace,
    resolve_source_column_names,
    sanitize_identifier,
)
from app.bronze.schema_mapping import spark_schema_to_json
from app.bronze.spark_session import build_spark_conf
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    DatabaseUnavailableError,
    SparkProcessingError,
    StorageUnavailableError,
)
from app.db.session import get_db
from app.main import create_application
from app.models.bronze_processing import BronzeProcessing
from app.models.data_source import DataSource
from app.models.dataset import Dataset
from app.models.ingestion_job import IngestionJob
from app.models.workspace import Workspace
from app.services.bronze_orchestrator import BronzeOrchestratorService
from tests.conftest import FakeObjectStorageService


class FakeBronzeSparkService:
    """Controllable fake Spark service for testing orchestrator state transitions and failures."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.raise_on_process: Optional[Exception] = None
        self.raise_on_preview: Optional[Exception] = None
        self.cumulative_rows: int = 0
        self.snapshot_counter: int = 1000
        self.records: list[dict[str, Any]] = []

    def process_raw_object_to_bronze(
        self,
        *,
        storage_service: Any,
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        ingestion_job_id: uuid.UUID,
        dataset_name: str,
        original_filename: str,
        file_format: str,
        content_checksum: str,
        source_bucket: str,
        source_object_key: str,
        namespace: Optional[str] = None,
        table_name: Optional[str] = None,
        schema_version: int = 1,
    ) -> BronzeExecutionResult:
        self.calls.append(
            {
                "workspace_id": workspace_id,
                "dataset_id": dataset_id,
                "ingestion_job_id": ingestion_job_id,
                "source_bucket": source_bucket,
                "source_object_key": source_object_key,
            }
        )
        # Exercise stream check so storage errors propagate faithfully
        stream = storage_service.get_object_stream(
            bucket_name=source_bucket,
            object_key=source_object_key,
        )
        raw_bytes = stream.read()
        if self.raise_on_process is not None:
            raise self.raise_on_process

        ns = namespace or build_workspace_namespace(workspace_id)
        tbl = table_name or build_bronze_table_name(dataset_name, dataset_id)
        line_count = max(1, len(raw_bytes.decode("utf-8", errors="ignore").splitlines()) - 1)
        self.cumulative_rows += line_count
        self.snapshot_counter += 1
        snap_id = str(self.snapshot_counter)
        for idx in range(line_count):
            self.records.append(
                {
                    "id": str(idx + 1),
                    "value": f"row_{len(self.records) + 1}",
                    "_lhx_record_id": str(uuid.uuid4()),
                    "_lhx_dataset_id": str(dataset_id),
                    "_lhx_workspace_id": str(workspace_id),
                    "_lhx_ingestion_job_id": str(ingestion_job_id),
                    "_lhx_ingested_at": "2026-12-05T00:00:00",
                    "_lhx_source_file": original_filename,
                    "_lhx_source_checksum": content_checksum,
                    "_lhx_schema_version": schema_version,
                }
            )

        return BronzeExecutionResult(
            records_read=line_count,
            write_outcome=BronzeWriteOutcome(
                catalog_name="lhx_bronze",
                namespace=ns,
                table_name=tbl,
                full_table_name=f"lhx_bronze.{ns}.{tbl}",
                iceberg_format_version=2,
                current_snapshot_id=snap_id,
                records_written=line_count,
                total_table_records=self.cumulative_rows,
                schema_json={
                    "format": "iceberg-spark-schema",
                    "field_count": 10,
                    "fields": [
                        {"name": "id", "spark_type": "string", "iceberg_type": "string", "nullable": True, "is_technical_metadata": False},
                        {"name": "_lhx_record_id", "spark_type": "string", "iceberg_type": "string", "nullable": False, "is_technical_metadata": True},
                    ],
                },
            ),
            column_rename_notes={},
        )

    def preview_table(
        self,
        *,
        catalog_name: str,
        namespace: str,
        table_name: str,
        limit: int,
        offset: int = 0,
    ) -> tuple[list[str], list[dict[str, Any]], int]:
        if self.raise_on_preview is not None:
            raise self.raise_on_preview
        sliced = self.records[offset : offset + limit]
        cols = list(self.records[0].keys()) if self.records else []
        return cols, sliced, len(self.records)


def _create_bronze_test_client(
    *,
    db_session: Session,
    fake_storage: FakeObjectStorageService,
    test_settings: Settings,
    orchestrator: BronzeOrchestratorService,
) -> Generator[TestClient, None, None]:
    application = create_application()

    def _override_db() -> Generator[Session, None, None]:
        yield db_session

    application.dependency_overrides[get_db] = _override_db
    application.dependency_overrides[get_storage_service] = lambda: fake_storage
    application.dependency_overrides[get_settings] = lambda: test_settings
    application.dependency_overrides[get_bronze_orchestrator] = lambda: orchestrator
    with TestClient(application) as tc:
        yield tc
    application.dependency_overrides.clear()


def _seed_ingested_dataset(
    db: Session,
    storage: FakeObjectStorageService,
    tmp_path: Path,
    bucket: str = "test-raw-bucket",
    filename: str = "orders.csv",
    content: bytes = b"id,customer\n1,Alice\n2,Bob\n",
    job_status: str = "COMPLETED",
) -> tuple[Workspace, Dataset, IngestionJob]:
    ws = Workspace(name=f"ws-{uuid.uuid4().hex[:8]}")
    db.add(ws)
    db.flush()

    source = DataSource(
        workspace_id=ws.id,
        name="Test Upload Source",
        source_type="file_upload",
        connection_status="active",
    )
    db.add(source)
    db.flush()

    ds_id = uuid.uuid4()
    obj_key = storage.build_object_key(ws.id, ds_id, filename)
    tmp_file = tmp_path / filename
    tmp_file.write_bytes(content)
    storage.upload_file(
        bucket_name=bucket,
        object_key=obj_key,
        file_path=tmp_file,
        content_type="text/csv",
    )

    dataset = Dataset(
        id=ds_id,
        workspace_id=ws.id,
        source_id=source.id,
        name="Orders Dataset",
        original_filename=filename,
        file_format="csv",
        file_size_bytes=len(content),
        storage_layer="raw",
        record_count=2,
        storage_bucket=bucket,
        storage_object_key=obj_key,
        storage_location=f"s3://{bucket}/{obj_key}",
        upload_status="completed",
        content_checksum="a" * 64,
        schema_metadata={"file_format": "csv", "columns": []},
    )
    db.add(dataset)
    db.flush()

    job = IngestionJob(
        workspace_id=ws.id,
        source_id=source.id,
        dataset_id=dataset.id,
        status=job_status.lower(),
        original_filename=filename,
        file_format="csv",
        file_size_bytes=len(content),
        records_processed=2,
    )
    db.add(job)
    db.commit()
    return ws, dataset, job


def test_identifier_sanitization_and_collision_safety() -> None:
    """Verify SQL-safe Iceberg identifiers and `_lhx_*` source column preservation."""
    assert sanitize_identifier("My Weird Dataset Name (2026)!") == "my_weird_dataset_name_2026"
    assert sanitize_identifier("123_events").startswith("t_123_events")
    assert sanitize_identifier("   ") == "dataset"

    ws_id = uuid.uuid4()
    ds_id = uuid.uuid4()
    ns = build_workspace_namespace(ws_id)
    tbl = build_bronze_table_name("Sales & Orders v1", ds_id)
    assert ns == f"bronze_ws_{ws_id.hex}"
    assert tbl.endswith(ds_id.hex[:8])

    cols, notes = resolve_source_column_names(
        ["customer_id", "_lhx_record_id", "amount", "amount", "_lhx_custom"]
    )
    assert cols == ["customer_id", "_src_lhx_record_id", "amount", "amount_2", "_src_lhx_custom"]
    assert "_lhx_record_id" in notes
    assert len(BRONZE_RESERVED_COLUMNS) == 8


def test_spark_and_iceberg_s3fileio_configuration() -> None:
    """Verify Iceberg S3FileIO configuration uses MinIO credentials without S3A mixing."""
    local_settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        spark_connect_url=None,
        minio_endpoint="minio:9000",
        minio_access_key="minio_user",
        minio_secret_key="minio_secret",
        minio_bucket_lakehouse="lakehousex-lakehouse",
        postgres_host="localhost",
        postgres_port=5434,
        postgres_db="lakehouse_db",
        postgres_user="postgres",
        postgres_password="pg_password",
        iceberg_catalog_type="jdbc",
    )
    iceberg_conf = build_iceberg_catalog_configs(local_settings)
    assert iceberg_conf["spark.sql.catalog.lhx_bronze.io-impl"] == "org.apache.iceberg.aws.s3.S3FileIO"
    assert iceberg_conf["spark.sql.catalog.lhx_bronze.s3.endpoint"] == "http://minio:9000"
    assert iceberg_conf["spark.sql.catalog.lhx_bronze.s3.path-style-access"] == "true"
    assert iceberg_conf["spark.sql.catalog.lhx_bronze.warehouse"] == "s3://lakehousex-lakehouse/warehouse"
    assert iceberg_conf["spark.sql.catalog.lhx_bronze.type"] == "jdbc"
    assert not any("s3a" in k.lower() for k in iceberg_conf)

    spark_conf = build_spark_conf(local_settings)
    assert "spark.sql.extensions" in spark_conf


def test_spark_schema_mapping_conversion() -> None:
    """Verify Spark StructType converts cleanly to Iceberg schema JSON metadata."""
    schema = StructType(
        [
            StructField("order_id", LongType(), nullable=False),
            StructField("customer_name", StringType(), nullable=True),
            StructField("_lhx_ingested_at", TimestampType(), nullable=False),
        ]
    )
    mapped = spark_schema_to_json(schema)
    assert mapped["type"] == "struct"
    assert len(mapped["fields"]) == 3
    by_name = {f["name"]: f for f in mapped["fields"]}
    assert by_name["order_id"]["type"] == "bigint"
    assert by_name["customer_name"]["is_technical"] is False
    assert by_name["_lhx_ingested_at"]["is_technical"] is True


def test_bronze_api_workflow_idempotency_and_reprocess(
    db_session: Session,
    fake_storage: FakeObjectStorageService,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    """Verify process -> idempotent hit -> reprocess -> list/detail/preview endpoints."""
    _, dataset, job = _seed_ingested_dataset(db_session, fake_storage, tmp_path)
    fake_spark = FakeBronzeSparkService()
    orchestrator = BronzeOrchestratorService(
        settings=test_settings,
        spark_service=fake_spark,  # type: ignore[arg-type]
    )

    for tc in _create_bronze_test_client(
        db_session=db_session,
        fake_storage=fake_storage,
        test_settings=test_settings,
        orchestrator=orchestrator,
    ):
        # 1. Initial processing
        resp = tc.post(f"/api/v1/bronze/process/{dataset.id}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["idempotent_hit"] is False
        assert body["processing"]["status"] == "COMPLETED"
        assert body["processing"]["records_read"] == 2
        assert body["processing"]["records_written"] == 2
        assert body["bronze_table"]["iceberg_format_version"] == 2
        table_id = body["bronze_table"]["id"]
        proc_id = body["processing"]["id"]

        # 2. Idempotent repeat call without reprocess=True does not invoke Spark again
        resp2 = tc.post(f"/api/v1/bronze/process/{dataset.id}")
        assert resp2.status_code == 200
        assert resp2.json()["idempotent_hit"] is True
        assert resp2.json()["processing"]["id"] == proc_id
        assert len(fake_spark.calls) == 1

        # 3. Explicit reprocess=True executes a new run and advances snapshot/record count
        resp3 = tc.post(
            f"/api/v1/bronze/process/{dataset.id}",
            json={"ingestion_job_id": str(job.id), "reprocess": True},
        )
        assert resp3.status_code == 200
        body3 = resp3.json()
        assert body3["idempotent_hit"] is False
        assert body3["processing"]["is_reprocess"] is True
        assert body3["bronze_table"]["record_count"] == 4
        assert len(fake_spark.calls) == 2

        # 4. List/detail/preview/processing inspection endpoints
        tables_resp = tc.get(f"/api/v1/bronze/tables?workspace_id={dataset.workspace_id}")
        assert tables_resp.status_code == 200
        assert tables_resp.json()["pagination"]["total"] == 1

        detail_resp = tc.get(f"/api/v1/bronze/tables/{table_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["record_count"] == 4

        preview_resp = tc.get(f"/api/v1/bronze/tables/{table_id}/preview?limit=2&offset=1")
        assert preview_resp.status_code == 200
        preview_data = preview_resp.json()
        assert preview_data["total_rows"] == 4
        assert preview_data["returned_rows"] == 2
        assert preview_data["offset"] == 1

        proc_list = tc.get(f"/api/v1/bronze/processing?dataset_id={dataset.id}&status=COMPLETED")
        assert proc_list.status_code == 200
        assert proc_list.json()["pagination"]["total"] == 2

        proc_detail = tc.get(f"/api/v1/bronze/processing/{proc_id}")
        assert proc_detail.status_code == 200
        assert proc_detail.json()["id"] == proc_id


def test_bronze_failure_modes_and_retry_counting(
    db_session: Session,
    fake_storage: FakeObjectStorageService,
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    """Verify missing dataset, missing raw object, active conflict, Spark failure, and retry."""
    ws, dataset, job = _seed_ingested_dataset(db_session, fake_storage, tmp_path)
    fake_spark = FakeBronzeSparkService()
    orchestrator = BronzeOrchestratorService(
        settings=test_settings,
        spark_service=fake_spark,  # type: ignore[arg-type]
    )

    for tc in _create_bronze_test_client(
        db_session=db_session,
        fake_storage=fake_storage,
        test_settings=test_settings,
        orchestrator=orchestrator,
    ):
        # Dataset not found -> 404
        assert tc.post(f"/api/v1/bronze/process/{uuid.uuid4()}").status_code == 404
        assert tc.get(f"/api/v1/bronze/tables/{uuid.uuid4()}").status_code == 404
        assert tc.get(f"/api/v1/bronze/processing/{uuid.uuid4()}").status_code == 404

        # Spark failure records FAILED run; subsequent retry increments retry_count
        fake_spark.raise_on_process = SparkProcessingError("Simulated Spark executor failure")
        fail_resp = tc.post(f"/api/v1/bronze/process/{dataset.id}")
        assert fail_resp.status_code == 500

        runs_after_fail = tc.get(f"/api/v1/bronze/processing?dataset_id={dataset.id}&status=FAILED").json()
        assert runs_after_fail["pagination"]["total"] == 1
        assert runs_after_fail["items"][0]["retry_count"] == 0
        assert "Simulated Spark executor failure" in runs_after_fail["items"][0]["error_message"]

        # Retry succeeds and increments retry_count to 1
        fake_spark.raise_on_process = None
        retry_resp = tc.post(f"/api/v1/bronze/process/{dataset.id}")
        assert retry_resp.status_code == 200
        assert retry_resp.json()["processing"]["retry_count"] == 1
        assert retry_resp.json()["processing"]["status"] == "COMPLETED"

        # Active RUNNING record blocks duplicate trigger with 409 Conflict
        active_job = IngestionJob(
            workspace_id=ws.id,
            source_id=dataset.source_id,
            dataset_id=dataset.id,
            status="completed",
            original_filename="active.csv",
            file_format="csv",
            file_size_bytes=10,
            records_processed=1,
        )
        db_session.add(active_job)
        db_session.flush()
        db_session.add(
            BronzeProcessing(
                workspace_id=ws.id,
                dataset_id=dataset.id,
                ingestion_job_id=active_job.id,
                status="RUNNING",
            )
        )
        db_session.commit()
        conflict_resp = tc.post(
            f"/api/v1/bronze/process/{dataset.id}",
            json={"ingestion_job_id": str(active_job.id)},
        )
        assert conflict_resp.status_code == 409

        # Raw object missing in MinIO (S3Error NoSuchKey wrapped in StorageUnavailableError) -> 404
        _, missing_ds, _ = _seed_ingested_dataset(
            db_session, fake_storage, tmp_path, filename="missing.csv"
        )
        fake_storage.objects.pop((missing_ds.storage_bucket, missing_ds.storage_object_key), None)
        no_such_key = S3Error(None, "NoSuchKey", "Object does not exist", "/raw/missing.csv", "req", "host")  # type: ignore[arg-type]
        storage_err = StorageUnavailableError("Unable to read stored dataset file from object storage.")
        storage_err.__cause__ = no_such_key
        fake_spark.raise_on_process = None

        def _missing_stream(*, bucket_name: str, object_key: str):
            raise storage_err

        fake_storage.get_object_stream = _missing_stream  # type: ignore[method-assign]
        missing_resp = tc.post(f"/api/v1/bronze/process/{missing_ds.id}")
        assert missing_resp.status_code == 404

        # MinIO unavailable (connection failure) -> 503
        def _offline_stream(*, bucket_name: str, object_key: str):
            raise StorageUnavailableError("MinIO connection refused.")

        fake_storage.get_object_stream = _offline_stream  # type: ignore[method-assign]
        offline_resp = tc.post(f"/api/v1/bronze/process/{missing_ds.id}")
        assert offline_resp.status_code == 503


def test_bronze_database_error_during_persist_marks_failed(
    db_session: Session,
    fake_storage: FakeObjectStorageService,
    test_settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify SQLAlchemy failure raises DatabaseUnavailableError rather than silent success."""
    _, dataset, _ = _seed_ingested_dataset(db_session, fake_storage, tmp_path, filename="db_fail.csv")
    fake_spark = FakeBronzeSparkService()
    orchestrator = BronzeOrchestratorService(
        settings=test_settings,
        spark_service=fake_spark,  # type: ignore[arg-type]
    )

    from sqlalchemy.exc import OperationalError

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise OperationalError("INSERT", {}, Exception("db connection dropped"))

    monkeypatch.setattr(orchestrator, "_execute_spark_and_persist", _boom)

    with pytest.raises(DatabaseUnavailableError):
        orchestrator.process_dataset(
            db=db_session,
            storage_service=fake_storage,  # type: ignore[arg-type]
            dataset_id=dataset.id,
        )
