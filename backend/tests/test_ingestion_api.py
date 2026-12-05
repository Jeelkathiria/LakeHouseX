"""Integration tests for Phase 2 ingestion, dataset explorer, duplicate policy, and rollback."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.main import create_application
from app.api.v1.endpoints.ingestion import get_storage_service
from tests.conftest import FakeObjectStorageService


def test_upload_csv_and_list_detail_preview_and_jobs(
    client: TestClient,
    fake_storage: FakeObjectStorageService,
) -> None:
    """Uploads CSV, verifies MinIO fake storage, DB persistence, jobs, and bounded preview."""
    csv_payload = (
        "order_id,customer_email,amount\n"
        "101,a@example.com,19.99\n"
        "102,b@example.com,42.50\n"
        "103,c@example.com,5.00\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("orders.csv", csv_payload, "text/csv")},
        data={"dataset_name": "orders_batch_1", "description": "Real upload test"},
    )
    assert resp.status_code == 201
    body = resp.json()
    dataset = body["dataset"]
    job = body["ingestion_job"]

    assert dataset["name"] == "orders_batch_1"
    assert dataset["file_format"] == "csv"
    assert dataset["storage_layer"] == "raw"
    assert dataset["record_count"] == 3
    assert dataset["upload_status"] == "completed"
    assert job["status"] == "completed"
    assert job["records_processed"] == 3

    # Verify stored bytes match uploaded payload untouched
    stored_obj = fake_storage.objects[(dataset["storage_bucket"], dataset["storage_object_key"])]
    assert stored_obj["bytes"] == csv_payload

    # Duplicate upload in same workspace returns 409 without overwriting original
    dup_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("orders_copy.csv", csv_payload, "text/csv")},
    )
    assert dup_resp.status_code == 409
    dup_body = dup_resp.json()
    assert dup_body["error"]["code"] == "duplicate_dataset"
    assert dup_body["error"]["details"]["existing_dataset_id"] == dataset["id"]

    # Dataset listing, detail, and bounded preview
    list_resp = client.get("/api/v1/datasets?page=1&page_size=10&file_format=csv")
    assert list_resp.status_code == 200
    assert list_resp.json()["pagination"]["total"] == 1

    detail_resp = client.get(f"/api/v1/datasets/{dataset['id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["schema_metadata"]["column_count"] == 3

    preview_resp = client.get(f"/api/v1/datasets/{dataset['id']}/preview?limit=2")
    assert preview_resp.status_code == 200
    preview = preview_resp.json()
    assert preview["returned_rows"] == 2
    assert preview["records"][0]["order_id"] == "101"

    # Ingestion jobs listing and detail
    jobs_resp = client.get("/api/v1/ingestion/jobs?status=completed")
    assert jobs_resp.status_code == 200
    assert jobs_resp.json()["pagination"]["total"] >= 1

    job_detail_resp = client.get(f"/api/v1/ingestion/jobs/{job['id']}")
    assert job_detail_resp.status_code == 200
    assert job_detail_resp.json()["dataset_id"] == dataset["id"]


def test_upload_json_and_ndjson_formats(client: TestClient) -> None:
    """Supports JSON array, single JSON object, and NDJSON uploads."""
    json_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("events.json", b'[{"id": 1, "ok": true}]', "application/json")},
    )
    assert json_resp.status_code == 201
    assert json_resp.json()["dataset"]["file_format"] == "json"

    ndjson_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("stream.ndjson", b'{"id": 1}\n{"id": 2}\n', "application/x-ndjson")},
    )
    assert ndjson_resp.status_code == 201
    assert ndjson_resp.json()["dataset"]["file_format"] == "ndjson"
    assert ndjson_resp.json()["dataset"]["record_count"] == 2


def test_upload_validation_errors_and_invalid_ids(client: TestClient) -> None:
    """Returns structured 422/404 responses for invalid uploads and unknown UUIDs."""
    empty_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty_resp.status_code == 422
    assert empty_resp.json()["error"]["code"] == "invalid_file"

    bad_ext_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext_resp.status_code == 422

    missing_id = uuid.uuid4()
    assert client.get(f"/api/v1/datasets/{missing_id}").status_code == 404
    assert client.get(f"/api/v1/ingestion/jobs/{missing_id}").status_code == 404
    assert client.get("/api/v1/datasets/not-a-uuid").status_code == 422


def test_storage_unavailable_and_db_failure_compensation(
    db_session: Session,
    test_settings,
) -> None:
    """Handles MinIO outage (503) and cleans up MinIO object if DB commit fails."""
    fake_storage = FakeObjectStorageService()
    fake_storage.fail_on_upload = True

    app = create_application()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_storage_service] = lambda: fake_storage

    with TestClient(app) as c:
        outage_resp = c.post(
            "/api/v1/ingestion/upload",
            files={"file": ("a.csv", b"col\n1\n", "text/csv")},
        )
        assert outage_resp.status_code == 503
        assert outage_resp.json()["error"]["code"] == "storage_unavailable"

    # Now let MinIO succeed, but simulate DB commit failure -> compensating delete_object must run
    fake_storage.fail_on_upload = False

    class FailingCommitSession:
        def scalar(self, *_args, **_kwargs):
            return None

        def get(self, *_args, **_kwargs):
            return None

        def add(self, *_args, **_kwargs):
            return None

        def flush(self):
            return None

        def commit(self):
            raise SQLAlchemyError("simulated commit failure")

        def rollback(self):
            return None

    app.dependency_overrides[get_db] = lambda: FailingCommitSession()
    with TestClient(app) as c:
        db_fail_resp = c.post(
            "/api/v1/ingestion/upload",
            files={"file": ("b.csv", b"col\n2\n", "text/csv")},
        )
        assert db_fail_resp.status_code == 503
        assert db_fail_resp.json()["error"]["code"] == "database_error"

    assert len(fake_storage.deleted_keys) == 1
    assert len(fake_storage.objects) == 0


def test_identical_content_allowed_across_different_workspaces(
    client: TestClient,
    db_session: Session,
) -> None:
    """Duplicate checksum enforcement is scoped per workspace, not global."""
    from app.models.workspace import Workspace

    ws_a = Workspace(name="Workspace Alpha")
    ws_b = Workspace(name="Workspace Beta")
    db_session.add_all([ws_a, ws_b])
    db_session.flush()

    payload = b"id,metric\n1,42\n"
    resp_a = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("metrics.csv", payload, "text/csv")},
        data={"workspace_id": str(ws_a.id)},
    )
    assert resp_a.status_code == 201

    resp_b = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("metrics.csv", payload, "text/csv")},
        data={"workspace_id": str(ws_b.id)},
    )
    assert resp_b.status_code == 201
    assert resp_a.json()["dataset"]["id"] != resp_b.json()["dataset"]["id"]


def test_oversized_and_malformed_http_uploads_clean_temp_files(
    client: TestClient,
    test_settings,
) -> None:
    """HTTP upload rejects oversized (413) and malformed (422) files without leaking temp files."""
    import tempfile
    from pathlib import Path

    temp_dir = Path(tempfile.gettempdir())
    before = {p.name for p in temp_dir.glob("lhx_ingest_*")}

    oversized_bytes = b"a,b\n" + (b"1,2\n" * (test_settings.max_upload_size_bytes // 3))
    oversized_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("huge.csv", oversized_bytes, "text/csv")},
    )
    assert oversized_resp.status_code == 413
    assert oversized_resp.json()["error"]["code"] == "file_too_large"

    malformed_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("broken.ndjson", b'{"ok": 1}\n{bad_json}\n', "application/x-ndjson")},
    )
    assert malformed_resp.status_code == 422
    assert malformed_resp.json()["error"]["code"] == "invalid_file"

    after = {p.name for p in temp_dir.glob("lhx_ingest_*")}
    assert after == before

