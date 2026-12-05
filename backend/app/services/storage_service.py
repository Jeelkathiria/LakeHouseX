"""MinIO object storage integration service."""

import logging
from pathlib import Path
from typing import Any, Optional
import uuid

from minio import Minio
from minio.error import S3Error
from urllib3.exceptions import HTTPError, MaxRetryError

from app.core.config import Settings, get_settings
from app.core.exceptions import StorageUnavailableError

logger = logging.getLogger(__name__)


class MinIOStorageService:
    """Reusable object storage service backed by MinIO."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[Minio] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client = client

    def _get_client(self) -> Minio:
        """Lazily initialize and return configured MinIO client."""
        if self._client is not None:
            return self._client

        if not self._settings.minio_access_key or not self._settings.minio_secret_key:
            raise StorageUnavailableError(
                "Object storage credentials are not configured."
            )

        self._client = Minio(
            endpoint=self._settings.minio_endpoint,
            access_key=self._settings.minio_access_key,
            secret_key=self._settings.minio_secret_key,
            secure=self._settings.minio_secure,
        )
        return self._client

    @staticmethod
    def build_object_key(
        workspace_id: uuid.UUID,
        dataset_id: uuid.UUID,
        filename: str,
    ) -> str:
        """Build deterministic collision-free MinIO object key."""
        return f"workspaces/{workspace_id}/datasets/{dataset_id}/original/{filename}"

    def ensure_bucket_exists(self, bucket_name: str) -> None:
        """Create the configured MinIO bucket if it does not already exist."""
        try:
            client = self._get_client()
            if not client.bucket_exists(bucket_name):
                client.make_bucket(bucket_name)
                logger.info("Created MinIO bucket '%s'", bucket_name)
        except StorageUnavailableError:
            raise
        except (S3Error, MaxRetryError, HTTPError, OSError, ValueError) as exc:
            logger.error("MinIO bucket initialization failed: %s", exc.__class__.__name__)
            raise StorageUnavailableError(
                "Unable to initialize object storage bucket."
            ) from exc

    def upload_file(
        self,
        *,
        bucket_name: str,
        object_key: str,
        file_path: Path,
        content_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        """Stream a local file to MinIO and verify stored object metadata."""
        self.ensure_bucket_exists(bucket_name)
        try:
            client = self._get_client()
            result = client.fput_object(
                bucket_name=bucket_name,
                object_name=object_key,
                file_path=str(file_path),
                content_type=content_type,
            )
            stat = client.stat_object(bucket_name=bucket_name, object_name=object_key)
            return {
                "bucket": bucket_name,
                "object_key": object_key,
                "etag": getattr(stat, "etag", None) or getattr(result, "etag", None),
                "size": getattr(stat, "size", None),
            }
        except StorageUnavailableError:
            raise
        except (S3Error, MaxRetryError, HTTPError, OSError, ValueError) as exc:
            logger.error("MinIO upload failed for '%s': %s", object_key, exc.__class__.__name__)
            raise StorageUnavailableError(
                "Failed to store uploaded file in object storage."
            ) from exc

    def stat_object(self, *, bucket_name: str, object_key: str) -> dict[str, Any]:
        """Verify and return metadata for an existing MinIO object."""
        try:
            client = self._get_client()
            stat = client.stat_object(bucket_name=bucket_name, object_name=object_key)
            return {
                "bucket": bucket_name,
                "object_key": object_key,
                "size": stat.size,
                "etag": stat.etag,
                "content_type": stat.content_type,
            }
        except StorageUnavailableError:
            raise
        except (S3Error, MaxRetryError, HTTPError, OSError, ValueError) as exc:
            logger.error("MinIO stat failed for '%s': %s", object_key, exc.__class__.__name__)
            raise StorageUnavailableError(
                "Unable to retrieve object metadata from storage."
            ) from exc

    def get_object_stream(self, *, bucket_name: str, object_key: str) -> Any:
        """Open a streaming reader for a stored MinIO object."""
        try:
            client = self._get_client()
            return client.get_object(bucket_name=bucket_name, object_name=object_key)
        except StorageUnavailableError:
            raise
        except (S3Error, MaxRetryError, HTTPError, OSError, ValueError) as exc:
            logger.error("MinIO read failed for '%s': %s", object_key, exc.__class__.__name__)
            raise StorageUnavailableError(
                "Unable to read stored dataset file from object storage."
            ) from exc

    def delete_object(self, *, bucket_name: str, object_key: str) -> bool:
        """Compensating cleanup helper to remove an uploaded object on rollback."""
        try:
            client = self._get_client()
            client.remove_object(bucket_name=bucket_name, object_name=object_key)
            logger.info("Cleaned up MinIO object '%s' after rollback", object_key)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Failed compensating cleanup for MinIO object '%s': %s",
                object_key,
                exc.__class__.__name__,
            )
            return False
