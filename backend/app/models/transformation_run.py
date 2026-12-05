"""TransformationRun ORM model tracking Phase 4 PySpark transformation executions."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, JSONBType, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bronze_table import BronzeTable
    from app.models.dataset import Dataset
    from app.models.rejected_record import RejectedRecordMetadata
    from app.models.transformation_metric import TransformationMetric
    from app.models.workspace import Workspace


class TransformationRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Execution history and lineage tracking for one PySpark transformation run."""

    __tablename__ = "transformation_runs"
    __table_args__ = (
        Index(
            "ix_transformation_runs_idempotency",
            "workspace_id",
            "dataset_id",
            "execution_key",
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
    silver_table_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("silver_tables.id", ondelete="SET NULL", use_alter=True, name="fk_tr_run_silver_table"),
        index=True,
        nullable=True,
    )
    source_snapshot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(30),
        index=True,
        server_default="PENDING",
        nullable=False,
    )
    execution_key: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    rules_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )
    is_retry: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    parent_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transformation_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    staged_valid_table: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    workspace: Mapped["Workspace"] = relationship(back_populates="transformation_runs")
    dataset: Mapped["Dataset"] = relationship(back_populates="transformation_runs")
    bronze_table: Mapped["BronzeTable"] = relationship(back_populates="transformation_runs")
    metric: Mapped[Optional["TransformationMetric"]] = relationship(
        back_populates="transformation_run",
        cascade="all, delete-orphan",
        uselist=False,
    )
    rejected_records: Mapped[list["RejectedRecordMetadata"]] = relationship(
        back_populates="transformation_run",
        cascade="all, delete-orphan",
    )
