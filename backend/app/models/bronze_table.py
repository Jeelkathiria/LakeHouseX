"""BronzeTable ORM model tracking Apache Iceberg Bronze tables."""

from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import BigInteger, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bronze_processing import BronzeProcessing
    from app.models.dataset import Dataset
    from app.models.transformation_run import TransformationRun
    from app.models.workspace import Workspace


class BronzeTable(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Metadata registry for an Apache Iceberg Bronze table stored in MinIO."""

    __tablename__ = "bronze_tables"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "namespace",
            "table_name",
            name="uq_bronze_tables_workspace_ns_table",
        ),
        UniqueConstraint(
            "workspace_id",
            "dataset_id",
            name="uq_bronze_tables_workspace_dataset",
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
    table_name: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    namespace: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    catalog_name: Mapped[str] = mapped_column(String(100), nullable=False)
    warehouse_location: Mapped[str] = mapped_column(String(500), nullable=False)
    iceberg_format_version: Mapped[int] = mapped_column(
        Integer,
        server_default="2",
        nullable=False,
    )
    current_snapshot_id: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
    )
    schema_json: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )
    record_count: Mapped[int] = mapped_column(
        BigInteger,
        server_default="0",
        nullable=False,
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="bronze_tables")
    dataset: Mapped["Dataset"] = relationship(back_populates="bronze_table")
    processing_runs: Mapped[list["BronzeProcessing"]] = relationship(
        back_populates="bronze_table",
        passive_deletes=True,
    )
    transformation_runs: Mapped[list["TransformationRun"]] = relationship(
        back_populates="bronze_table",
        cascade="all, delete-orphan",
    )
