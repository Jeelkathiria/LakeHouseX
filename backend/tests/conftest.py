"""Isolated Pytest fixtures for LakeHouseX backend tests."""

from collections.abc import Generator
import io
import os
from pathlib import Path
from typing import Any
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.endpoints.ingestion import get_storage_service
from app.core.config import Settings, get_settings
from app.core.exceptions import StorageUnavailableError
from app.db.session import get_db
from app.main import create_application
from app.models import Base


class FakeObjectStorageService:
    """In-memory MinIO-compatible fake for isolated API and compensation tests."""

    def __init__(self) -> None:
        self.buckets: set[str] = set()
        self.objects: dict[tuple[str, str], dict[str, Any]] = {}
        self.fail_on_upload: bool = False
        self.deleted_keys: list[tuple[str, str]] = []

    @staticmethod
    def build_object_key(
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        filename: str,
    ) -> str:
        return f"workspaces/{workspace_id}/datasets/{dataset_id}/original/{filename}"

    def ensure_bucket_exists(self, bucket_name: str) -> None:
        if self.fail_on_upload:
            raise StorageUnavailableError("Object storage service is currently unavailable.")
        self.buckets.add(bucket_name)

    def upload_file(
        self,
        *,
        bucket_name: str,
        object_key: str,
        file_path: Path,
        content_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        if self.fail_on_upload:
            raise StorageUnavailableError("Object storage service is currently unavailable.")
        self.ensure_bucket_exists(bucket_name)
        raw = file_path.read_bytes()
        self.objects[(bucket_name, object_key)] = {
            "bytes": raw,
            "content_type": content_type,
            "size": len(raw),
            "etag": "fake-etag",
        }
        return {
            "bucket": bucket_name,
            "object_key": object_key,
            "etag": "fake-etag",
            "size": len(raw),
        }

    def stat_object(self, *, bucket_name: str, object_key: str) -> dict[str, Any]:
        item = self.objects.get((bucket_name, object_key))
        if item is None:
            raise StorageUnavailableError("Object not found in storage.")
        return {
            "bucket": bucket_name,
            "object_key": object_key,
            "size": item["size"],
            "etag": item["etag"],
            "content_type": item["content_type"],
        }

    def get_object_stream(self, *, bucket_name: str, object_key: str) -> io.BytesIO:
        item = self.objects.get((bucket_name, object_key))
        if item is None:
            raise StorageUnavailableError("Object not found in storage.")
        return io.BytesIO(item["bytes"])

    def delete_object(self, *, bucket_name: str, object_key: str) -> bool:
        self.deleted_keys.append((bucket_name, object_key))
        self.objects.pop((bucket_name, object_key), None)
        return True


@pytest.fixture(scope="session")
def test_engine():
    """Create an isolated test database engine (never touches development data)."""
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if test_db_url:
        engine = create_engine(test_db_url, pool_pre_ping=True)
    else:
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(engine, "connect")
        def _sqlite_do_connect(dbapi_connection: Any, _connection_record: Any) -> None:
            # Disable pysqlite implicit transactions so SAVEPOINT rollbacks isolate every test
            dbapi_connection.isolation_level = None

        @event.listens_for(engine, "begin")
        def _sqlite_do_begin(conn: Any) -> None:
            conn.exec_driver_sql("BEGIN")

    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def db_session(test_engine) -> Generator[Session, None, None]:
    """Provide a clean transactional session rolled back after each test."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def fake_storage() -> FakeObjectStorageService:
    """Provide isolated in-memory object storage fake."""
    return FakeObjectStorageService()


@pytest.fixture
def test_settings() -> Settings:
    """Provide deterministic test settings."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="test",
        minio_bucket_raw="test-raw-bucket",
        max_upload_size_bytes=1024 * 1024,
        upload_chunk_size_bytes=4096,
        preview_max_rows=50,
        schema_sample_limit=5,
    )


@pytest.fixture
def client(
    db_session: Session,
    fake_storage: FakeObjectStorageService,
    test_settings: Settings,
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to isolated DB and storage fakes."""
    application = create_application()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    application.dependency_overrides[get_db] = _override_get_db
    application.dependency_overrides[get_storage_service] = lambda: fake_storage
    application.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(application) as test_client:
        yield test_client
    application.dependency_overrides.clear()
