"""Unit tests for MinIOStorageService behavior, error handling, and cleanup."""

from pathlib import Path
import uuid
from unittest.mock import MagicMock

import pytest
from urllib3.exceptions import MaxRetryError

from app.core.config import Settings
from app.core.exceptions import StorageUnavailableError
from app.services.storage_service import MinIOStorageService


def test_storage_bucket_init_upload_and_stat(tmp_path: Path) -> None:
    """Ensures bucket creation, fput_object upload, and stat_object metadata check."""
    sample_file = tmp_path / "orders.csv"
    sample_file.write_text("id,amount\n1,42.5\n", encoding="utf-8")

    mock_client = MagicMock()
    mock_client.bucket_exists.return_value = False
    mock_client.fput_object.return_value = MagicMock(etag="abc123")
    mock_client.stat_object.return_value = MagicMock(
        size=sample_file.stat().st_size,
        etag="abc123",
        content_type="text/csv",
    )

    service = MinIOStorageService(client=mock_client)
    ws_id = uuid.uuid4()
    ds_id = uuid.uuid4()
    key = service.build_object_key(ws_id, ds_id, "orders.csv")
    assert key == f"workspaces/{ws_id}/datasets/{ds_id}/original/orders.csv"

    uploaded = service.upload_file(
        bucket_name="lakehousex-raw",
        object_key=key,
        file_path=sample_file,
        content_type="text/csv",
    )

    mock_client.make_bucket.assert_called_once_with("lakehousex-raw")
    mock_client.fput_object.assert_called_once_with(
        bucket_name="lakehousex-raw",
        object_name=key,
        file_path=str(sample_file),
        content_type="text/csv",
    )
    assert uploaded["etag"] == "abc123"
    assert uploaded["size"] == sample_file.stat().st_size

    stat = service.stat_object(bucket_name="lakehousex-raw", object_key=key)
    assert stat["object_key"] == key


def test_storage_raises_safe_error_when_minio_unavailable(tmp_path: Path) -> None:
    """Unavailable MinIO or missing credentials raise 503 StorageUnavailableError safely."""
    sample_file = tmp_path / "orders.csv"
    sample_file.write_text("id\n1\n", encoding="utf-8")

    settings_no_creds = Settings(
        _env_file=None,  # type: ignore[call-arg]
        minio_access_key=None,
        minio_secret_key=None,
    )
    unconfigured = MinIOStorageService(settings=settings_no_creds)
    with pytest.raises(StorageUnavailableError, match="not configured"):
        unconfigured.ensure_bucket_exists("lakehousex-raw")

    failing_client = MagicMock()
    failing_client.bucket_exists.side_effect = MaxRetryError(None, "http://minio:9000")
    failing_service = MinIOStorageService(client=failing_client)
    with pytest.raises(StorageUnavailableError, match="Unable to initialize"):
        failing_service.upload_file(
            bucket_name="lakehousex-raw",
            object_key="k",
            file_path=sample_file,
        )
