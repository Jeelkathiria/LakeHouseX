"""Pipeline and PipelineRun ORM models."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.workspace import Workspace


class Pipeline(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Data pipeline definition metadata."""

    __tablename__ = "pipelines"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_pipelines_workspace_name"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    configuration: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )
    schedule: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="pipelines")
    runs: Mapped[list["PipelineRun"]] = relationship(
        back_populates="pipeline",
        cascade="all, delete-orphan",
    )


class PipelineRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Execution history record for a data pipeline and Apache Airflow DAG run."""

    __tablename__ = "pipeline_runs"
    __table_args__ = (
        Index("ix_pipeline_runs_airflow_dag_run", "airflow_dag_id", "airflow_dag_run_id"),
    )

    pipeline_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("pipelines.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    dataset_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    bronze_table_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bronze_tables.id", ondelete="SET NULL"),
        nullable=True,
    )
    silver_table_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("silver_tables.id", ondelete="SET NULL"),
        nullable=True,
    )
    gold_table_ids: Mapped[list[str]] = mapped_column(
        JSONBType,
        default=list,
        nullable=False,
    )
    airflow_dag_id: Mapped[Optional[str]] = mapped_column(String(150), index=True, nullable=True)
    airflow_dag_run_id: Mapped[Optional[str]] = mapped_column(String(200), index=True, nullable=True)
    trigger_source: Mapped[str] = mapped_column(
        String(40),
        server_default="manual",
        nullable=False,
    )
    execution_key: Mapped[Optional[str]] = mapped_column(String(128), index=True, nullable=True)
    status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        server_default="pending",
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
    records_processed: Mapped[int] = mapped_column(
        BigInteger,
        server_default="0",
        nullable=False,
    )
    failed_task: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    task_states: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )

    pipeline: Mapped["Pipeline"] = relationship(back_populates="runs")
