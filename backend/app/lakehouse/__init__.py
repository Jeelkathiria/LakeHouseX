"""Phase 5 Silver & Gold Apache Iceberg lakehouse engine package."""

from app.lakehouse.gold_engine import GoldExecutionOutcome, GoldSparkService
from app.lakehouse.silver_service import (
    SilverSparkService,
    SilverWriteOutcome,
    build_rejected_namespace,
    build_rejected_table_name,
    build_silver_namespace,
    build_silver_table_name,
)

__all__ = [
    "SilverSparkService",
    "SilverWriteOutcome",
    "GoldSparkService",
    "GoldExecutionOutcome",
    "build_silver_namespace",
    "build_silver_table_name",
    "build_rejected_namespace",
    "build_rejected_table_name",
]
