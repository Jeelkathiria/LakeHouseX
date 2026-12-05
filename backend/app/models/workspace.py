"""Workspace and WorkspaceMember ORM models."""

from typing import TYPE_CHECKING, Optional
import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.bronze_processing import BronzeProcessing
    from app.models.bronze_table import BronzeTable
    from app.models.data_source import DataSource
    from app.models.dataset import Dataset
    from app.models.gold_table import GoldTable
    from app.models.gold_transformation import GoldTransformation
    from app.models.ingestion_job import IngestionJob
    from app.models.pipeline import Pipeline
    from app.models.silver_table import SilverTable
    from app.models.transformation_rule import TransformationRule
    from app.models.transformation_run import TransformationRun
    from app.models.user import User


class Workspace(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Logical LakeHouseX workspace grouping sources, datasets, and pipelines."""

    __tablename__ = "workspaces"

    name: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    members: Mapped[list["WorkspaceMember"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    data_sources: Mapped[list["DataSource"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    datasets: Mapped[list["Dataset"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    ingestion_jobs: Mapped[list["IngestionJob"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    pipelines: Mapped[list["Pipeline"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    bronze_tables: Mapped[list["BronzeTable"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    bronze_processing_runs: Mapped[list["BronzeProcessing"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    transformation_rules: Mapped[list["TransformationRule"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    transformation_runs: Mapped[list["TransformationRun"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    silver_tables: Mapped[list["SilverTable"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    gold_transformations: Mapped[list["GoldTransformation"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )
    gold_tables: Mapped[list["GoldTable"]] = relationship(
        back_populates="workspace",
        cascade="all, delete-orphan",
    )


class WorkspaceMember(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Association between a user and a workspace with an assigned role."""

    __tablename__ = "workspace_members"
    __table_args__ = (
        UniqueConstraint("user_id", "workspace_id", name="uq_workspace_members_user_workspace"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(50), server_default="member", nullable=False)

    user: Mapped["User"] = relationship(back_populates="memberships")
    workspace: Mapped["Workspace"] = relationship(back_populates="members")
