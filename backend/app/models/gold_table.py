"""GoldTable ORM model tracking Apache Iceberg Gold analytical datasets."""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.gold_transformation import GoldTransformation
    from app.models.workspace import Workspace


class GoldTable(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Metadata registry for an analytics-ready Apache Iceberg Gold table."""

    __tablename__ = "gold_tables"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "namespace",
            "table_name",
            name="uq_gold_tables_workspace_ns_table",
        ),
        UniqueConstraint(
            "workspace_id",
            "gold_transformation_id",
            name="uq_gold_tables_workspace_transformation",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    gold_transformation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("gold_transformations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    table_name: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    namespace: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    catalog_name: Mapped[str] = mapped_column(String(100), nullable=False)
    warehouse_location: Mapped[str] = mapped_column(String(500), nullable=False)
    iceberg_format_version: Mapped[int] = mapped_column(Integer, server_default="2", nullable=False)
    current_snapshot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    schema_json: Mapped[dict[str, Any]] = mapped_column(JSONBType, default=dict, nullable=False)
    record_count: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    last_execution_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    last_executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    workspace: Mapped["Workspace"] = relationship(back_populates="gold_tables")
    gold_transformation: Mapped["GoldTransformation"] = relationship(back_populates="gold_table")
