"""DataSource ORM model."""

from typing import TYPE_CHECKING, Any
import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.dataset import Dataset
    from app.models.ingestion_job import IngestionJob
    from app.models.workspace import Workspace


class DataSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Configured upstream data source metadata (CSV, JSON, REST API)."""

    __tablename__ = "data_sources"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_data_sources_workspace_name"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    connection_status: Mapped[str] = mapped_column(
        String(50),
        server_default="pending",
        nullable=False,
    )
    configuration: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )

    workspace: Mapped["Workspace"] = relationship(back_populates="data_sources")
    datasets: Mapped[list["Dataset"]] = relationship(
        back_populates="source",
        passive_deletes=True,
    )
    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
