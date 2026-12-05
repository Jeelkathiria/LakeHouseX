"""SilverTable ORM model tracking Apache Iceberg Silver & quarantined Rejected tables."""

from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import BigInteger, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bronze_table import BronzeTable
    from app.models.dataset import Dataset
    from app.models.transformation_run import TransformationRun
    from app.models.workspace import Workspace


class SilverTable(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Metadata registry for a cleaned Apache Iceberg Silver table and rejected Iceberg store."""

    __tablename__ = "silver_tables"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "namespace",
            "table_name",
            name="uq_silver_tables_workspace_ns_table",
        ),
        UniqueConstraint(
            "workspace_id",
            "dataset_id",
            name="uq_silver_tables_workspace_dataset",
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
    bronze_table_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bronze_tables.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    latest_transformation_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transformation_runs.id", ondelete="SET NULL", use_alter=True, name="fk_silver_latest_run"),
        index=True,
        nullable=True,
    )
    table_name: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    namespace: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    catalog_name: Mapped[str] = mapped_column(String(100), nullable=False)
    warehouse_location: Mapped[str] = mapped_column(String(500), nullable=False)
    rejected_table_name: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    rejected_record_count: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    iceberg_format_version: Mapped[int] = mapped_column(Integer, server_default="2", nullable=False)
    current_snapshot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    rejected_snapshot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    schema_json: Mapped[dict[str, Any]] = mapped_column(JSONBType, default=dict, nullable=False)
    record_count: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="silver_tables")
    dataset: Mapped["Dataset"] = relationship(back_populates="silver_table")
    bronze_table: Mapped["BronzeTable"] = relationship()
    latest_run: Mapped[Optional["TransformationRun"]] = relationship(
        foreign_keys=[latest_transformation_run_id],
        post_update=True,
    )
