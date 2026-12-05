"""Dataset ORM model."""

from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import BigInteger, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bronze_processing import BronzeProcessing
    from app.models.bronze_table import BronzeTable
    from app.models.data_source import DataSource
    from app.models.ingestion_job import IngestionJob
    from app.models.quality_result import QualityResult
    from app.models.silver_table import SilverTable
    from app.models.transformation_rule import TransformationRule
    from app.models.transformation_run import TransformationRun
    from app.models.workspace import Workspace


class Dataset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Registered lakehouse dataset metadata across Bronze, Silver, and Gold layers."""

    __tablename__ = "datasets"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "storage_layer",
            "name",
            name="uq_datasets_workspace_layer_name",
        ),
        UniqueConstraint(
            "workspace_id",
            "content_checksum",
            name="uq_datasets_workspace_checksum",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("data_sources.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_format: Mapped[str] = mapped_column(String(50), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    storage_layer: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    record_count: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    schema_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )
    storage_bucket: Mapped[str] = mapped_column(String(120), nullable=False)
    storage_object_key: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    storage_location: Mapped[str] = mapped_column(String(500), nullable=False)
    upload_status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        server_default="completed",
        nullable=False,
    )
    content_checksum: Mapped[str] = mapped_column(String(64), index=True, nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="datasets")
    source: Mapped[Optional["DataSource"]] = relationship(back_populates="datasets")
    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(
        back_populates="dataset",
        passive_deletes=True,
    )
    quality_results: Mapped[list["QualityResult"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
    )
    bronze_table: Mapped[Optional["BronzeTable"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
        uselist=False,
    )
    bronze_processing_runs: Mapped[list["BronzeProcessing"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
    )
    transformation_rules: Mapped[list["TransformationRule"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
    )
    transformation_runs: Mapped[list["TransformationRun"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
    )
    silver_table: Mapped[Optional["SilverTable"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
        uselist=False,
    )
