"""RejectedRecordMetadata ORM model preserving invalid records & failure reasons."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, JSONBType, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.dataset import Dataset
    from app.models.transformation_run import TransformationRun
    from app.models.workspace import Workspace


class RejectedRecordMetadata(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Quarantined invalid record preserving original Bronze payload and failure reason."""

    __tablename__ = "rejected_record_metadata"
    __table_args__ = (
        Index(
            "ix_rejected_records_ws_run",
            "workspace_id",
            "transformation_run_id",
        ),
        Index(
            "ix_rejected_records_ws_dataset",
            "workspace_id",
            "dataset_id",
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
    transformation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transformation_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    bronze_record_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    failed_column: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    failed_rule: Mapped[str] = mapped_column(String(150), nullable=False)
    rejection_reason: Mapped[str] = mapped_column(Text, nullable=False)
    original_record: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )
    rejected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    reprocessed: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    transformation_run: Mapped["TransformationRun"] = relationship(
        back_populates="rejected_records"
    )
    workspace: Mapped["Workspace"] = relationship()
    dataset: Mapped["Dataset"] = relationship()
