"""TransformationMetric ORM model storing Spark-computed transformation metrics."""

from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import BigInteger, ForeignKey, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, JSONBType, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.dataset import Dataset
    from app.models.transformation_run import TransformationRun
    from app.models.workspace import Workspace


class TransformationMetric(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Exact reconciled record and quality metrics emitted by Spark execution."""

    __tablename__ = "transformation_metrics"

    transformation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("transformation_runs.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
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
    input_records: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    processed_records: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    rejected_records: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    duplicates_detected: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    duplicates_removed: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    nulls_detected: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    type_conversion_failures: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    validation_failures: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    warnings_count: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    empty_rows_detected: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    duration_ms: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    column_metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )

    transformation_run: Mapped["TransformationRun"] = relationship(back_populates="metric")
    workspace: Mapped["Workspace"] = relationship()
    dataset: Mapped["Dataset"] = relationship()
