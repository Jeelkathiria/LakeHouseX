"""BronzeProcessing ORM model tracking Bronze Iceberg processing runs."""

from datetime import datetime
from typing import TYPE_CHECKING, Optional
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bronze_table import BronzeTable
    from app.models.dataset import Dataset
    from app.models.ingestion_job import IngestionJob
    from app.models.workspace import Workspace


class BronzeProcessing(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Execution tracking record for writing an ingested dataset into a Bronze Iceberg table."""

    __tablename__ = "bronze_processing"
    __table_args__ = (
        Index(
            "ix_bronze_processing_identity",
            "workspace_id",
            "dataset_id",
            "ingestion_job_id",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    ingestion_job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("ingestion_jobs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    bronze_table_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bronze_tables.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(30),
        index=True,
        server_default="PENDING",
        nullable=False,
    )
    records_read: Mapped[int] = mapped_column(
        BigInteger,
        server_default="0",
        nullable=False,
    )
    records_written: Mapped[int] = mapped_column(
        BigInteger,
        server_default="0",
        nullable=False,
    )
    snapshot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_reprocess: Mapped[bool] = mapped_column(
        Boolean,
        server_default="false",
        nullable=False,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    duration_ms: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(
        Integer,
        server_default="0",
        nullable=False,
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="bronze_processing_runs")
    dataset: Mapped["Dataset"] = relationship(back_populates="bronze_processing_runs")
    ingestion_job: Mapped["IngestionJob"] = relationship(back_populates="bronze_processing_runs")
    bronze_table: Mapped[Optional["BronzeTable"]] = relationship(back_populates="processing_runs")
