"""GoldTransformation ORM model storing configurable analytical transformation definitions."""

from typing import TYPE_CHECKING, Any, Optional
import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import JSONBType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.gold_table import GoldTable
    from app.models.workspace import Workspace


class GoldTransformation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Configurable, SQL-safe Gold aggregation and business transformation definition."""

    __tablename__ = "gold_transformations"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "name",
            name="uq_gold_transformations_workspace_name",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    input_silver_table_ids: Mapped[list[str]] = mapped_column(JSONBType, default=list, nullable=False)
    join_config: Mapped[dict[str, Any]] = mapped_column(JSONBType, default=dict, nullable=False)
    selected_columns: Mapped[list[str]] = mapped_column(JSONBType, default=list, nullable=False)
    grouping_columns: Mapped[list[Any]] = mapped_column(JSONBType, default=list, nullable=False)
    aggregations: Mapped[list[dict[str, Any]]] = mapped_column(JSONBType, default=list, nullable=False)
    derived_columns: Mapped[list[dict[str, Any]]] = mapped_column(JSONBType, default=list, nullable=False)
    filter_conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSONBType, default=list, nullable=False)
    order_by: Mapped[list[dict[str, Any]]] = mapped_column(JSONBType, default=list, nullable=False)
    result_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_table_name: Mapped[str] = mapped_column(String(180), nullable=False)
    write_mode: Mapped[str] = mapped_column(String(30), server_default="overwrite", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="gold_transformations")
    gold_table: Mapped[Optional["GoldTable"]] = relationship(
        back_populates="gold_transformation",
        cascade="all, delete-orphan",
        uselist=False,
    )
