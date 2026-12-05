"""IngestionJob ORM model."""

from datetime import datetime
from typing import TYPE_CHECKING, Optional
import uuid

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bronze_processing import BronzeProcessing
    from app.models.data_source import DataSource
    from app.models.dataset import Dataset
    from app.models.workspace import Workspace


class IngestionJob(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Tracked ingestion job metadata from a data source into a dataset."""

    __tablename__ = "ingestion_jobs"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    dataset_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        server_default="pending",
        nullable=False,
    )
    original_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    file_format: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    content_checksum: Mapped[Optional[str]] = mapped_column(
        String(64),
        index=True,
        nullable=True,
    )
    records_processed: Mapped[int] = mapped_column(
        BigInteger,
        server_default="0",
        nullable=False,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="ingestion_jobs")
    source: Mapped["DataSource"] = relationship(back_populates="ingestion_jobs")
    dataset: Mapped[Optional["Dataset"]] = relationship(back_populates="ingestion_jobs")
    bronze_processing_runs: Mapped[list["BronzeProcessing"]] = relationship(
        back_populates="ingestion_job",
        cascade="all, delete-orphan",
    )
