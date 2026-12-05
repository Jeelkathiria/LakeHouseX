"""TransformationRule ORM model storing reusable Phase 4 transformation & validation rules."""

from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.dataset import Dataset
    from app.models.workspace import Workspace


class TransformationRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Reusable, configurable transformation or validation rule scoped to a workspace/dataset."""

    __tablename__ = "transformation_rules"
    __table_args__ = (
        Index(
            "ix_transformation_rules_scope_order",
            "workspace_id",
            "dataset_id",
            "execution_order",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    dataset_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    column_name: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    transformation_type: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    configuration: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    execution_order: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="transformation_rules")
    dataset: Mapped[Optional["Dataset"]] = relationship(back_populates="transformation_rules")
