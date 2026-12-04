"""QualityResult ORM model."""

from typing import TYPE_CHECKING, Any
import uuid

from sqlalchemy import BigInteger, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import CreatedAtMixin, JSONBType, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.dataset import Dataset


class QualityResult(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Data quality rule evaluation metadata for a dataset."""

    __tablename__ = "quality_results"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    rule_name: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    total_records: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    failed_records: Mapped[int] = mapped_column(BigInteger, server_default="0", nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONBType,
        default=dict,
        nullable=False,
    )

    dataset: Mapped["Dataset"] = relationship(back_populates="quality_results")
