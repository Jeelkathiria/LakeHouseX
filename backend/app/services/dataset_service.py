"""Dataset query and bounded MinIO preview service."""

import math
from typing import Any, Optional
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ResourceNotFoundError
from app.models.dataset import Dataset
from app.services.schema_detector import read_bounded_preview
from app.services.storage_service import MinIOStorageService


class DatasetService:
    """Business logic for listing, inspecting, and previewing registered datasets."""

    def list_datasets(
        self,
        *,
        db: Session,
        page: int,
        page_size: int,
        file_format: Optional[str] = None,
        storage_layer: Optional[str] = None,
        workspace_id: Optional[uuid.UUID] = None,
        search: Optional[str] = None,
    ) -> tuple[list[Dataset], int, int]:
        """Return paginated datasets matching optional filters."""
        filters = []
        if file_format:
            filters.append(Dataset.file_format == file_format.strip().lower())
        if storage_layer:
            filters.append(Dataset.storage_layer == storage_layer.strip().lower())
        if workspace_id:
            filters.append(Dataset.workspace_id == workspace_id)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            filters.append(Dataset.name.ilike(pattern))

        count_stmt = select(func.count()).select_from(Dataset)
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = int(db.scalar(count_stmt) or 0)

        stmt = (
            select(Dataset)
            .where(*filters)
            .order_by(Dataset.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list(db.scalars(stmt).all())
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return items, total, total_pages

    def get_dataset(self, *, db: Session, dataset_id: uuid.UUID) -> Dataset:
        """Return dataset metadata or raise 404."""
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            raise ResourceNotFoundError(
                f"Dataset '{dataset_id}' was not found.",
                code="dataset_not_found",
            )
        return dataset

    def preview_dataset(
        self,
        *,
        db: Session,
        storage_service: MinIOStorageService,
        dataset_id: uuid.UUID,
        limit: int,
    ) -> tuple[Dataset, list[str], list[dict[str, Any]]]:
        """Stream a bounded preview of actual records from the stored MinIO object."""
        dataset = self.get_dataset(db=db, dataset_id=dataset_id)
        stream = storage_service.get_object_stream(
            bucket_name=dataset.storage_bucket,
            object_key=dataset.storage_object_key,
        )
        try:
            columns, records = read_bounded_preview(
                stream=stream,
                file_format=dataset.file_format,
                limit=limit,
            )
            return dataset, columns, records
        finally:
            if hasattr(stream, "close"):
                stream.close()
            if hasattr(stream, "release_conn"):
                stream.release_conn()


dataset_service = DatasetService()
