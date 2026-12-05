"""Live MinIO integration test (skips cleanly if MinIO service is offline)."""

from pathlib import Path
import socket
import uuid

import pytest

from app.core.config import get_settings
from app.services.storage_service import MinIOStorageService


def _is_minio_reachable(endpoint: str) -> bool:
    host, _, port_str = endpoint.partition(":")
    port = int(port_str or 9000)
    try:
        with socket.create_connection((host, port), timeout=1.5):
            return True
    except OSError:
        return False


def test_live_minio_roundtrip(tmp_path: Path) -> None:
    """Verify real MinIO bucket creation, upload, stat, stream read, and cleanup."""
    settings = get_settings()
    if not settings.minio_access_key or not settings.minio_secret_key:
        pytest.skip("MinIO credentials not configured in environment.")
    if not _is_minio_reachable(settings.minio_endpoint):
        pytest.skip(f"MinIO is not reachable at {settings.minio_endpoint}.")

    service = MinIOStorageService(settings=settings)
    sample_file = tmp_path / "live_minio_test.csv"
    payload = b"id,value\n1,alpha\n"
    sample_file.write_bytes(payload)

    key = service.build_object_key(uuid.uuid4(), uuid.uuid4(), "live_minio_test.csv")
    try:
        uploaded = service.upload_file(
            bucket_name=settings.minio_bucket_raw,
            object_key=key,
            file_path=sample_file,
            content_type="text/csv",
        )
        assert uploaded["size"] == len(payload)

        stat = service.stat_object(
            bucket_name=settings.minio_bucket_raw,
            object_key=key,
        )
        assert stat["size"] == len(payload)
        assert stat["object_key"] == key

        stream = service.get_object_stream(
            bucket_name=settings.minio_bucket_raw,
            object_key=key,
        )
        try:
            assert stream.read() == payload
        finally:
            stream.close()
            stream.release_conn()
    finally:
        service.delete_object(bucket_name=settings.minio_bucket_raw, object_key=key)
