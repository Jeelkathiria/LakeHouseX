"""Transformation rule types, target schema types, and canonical execution key helpers."""

from dataclasses import dataclass, field
import hashlib
import json
from typing import Any, Optional
import uuid

SUPPORTED_TARGET_TYPES: dict[str, str] = {
    "string": "string",
    "str": "string",
    "text": "string",
    "integer": "int",
    "int": "int",
    "long": "bigint",
    "bigint": "bigint",
    "decimal": "decimal(38,10)",
    "numeric": "decimal(38,10)",
    "float": "float",
    "double": "double",
    "boolean": "boolean",
    "bool": "boolean",
    "date": "date",
    "timestamp": "timestamp",
    "datetime": "timestamp",
    "email": "email",
    "phone": "phone",
    "json": "json",
    "json/object": "json",
    "object": "json",
}

SUPPORTED_RULE_TYPES: frozenset[str] = frozenset(
    {
        "trim",
        "cast_type",
        "replace_null",
        "normalize_date",
        "deduplicate",
        "validate_email",
        "validate_phone",
        "validate_range",
        "validate_not_null",
        "validate_columns",
        "drop_empty_rows",
        "rename_column",
        "drop_columns",
    }
)


def normalize_target_type(raw_type: str) -> str:
    """Normalize a user-configured target type name or raise ValueError if unsupported."""
    key = (raw_type or "").strip().lower()
    if key in SUPPORTED_TARGET_TYPES:
        return SUPPORTED_TARGET_TYPES[key]
    if key.startswith("decimal(") and key.endswith(")"):
        return key
    raise ValueError(
        f"Unsupported target schema type '{raw_type}'. Allowed: {sorted(SUPPORTED_TARGET_TYPES.keys())}"
    )


@dataclass(slots=True)
class TransformationRuleSpec:
    """Normalized immutable rule descriptor used by the Spark transformation engine."""

    rule_id: str
    name: str
    transformation_type: str
    column_name: Optional[str] = None
    configuration: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    execution_order: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize rule specification cleanly for audit snapshots."""
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "column_name": self.column_name,
            "transformation_type": self.transformation_type,
            "configuration": self.configuration,
            "enabled": self.enabled,
            "execution_order": self.execution_order,
        }


def compute_execution_key(
    *,
    workspace_id: uuid.UUID,
    dataset_id: uuid.UUID,
    bronze_snapshot_id: Optional[str],
    schema_targets: dict[str, Any],
    rules: list[TransformationRuleSpec],
    duplicate_policy: str,
) -> str:
    """Compute a deterministic SHA-256 idempotency key for a transformation configuration."""
    canonical_rules = [
        {
            "name": r.name,
            "column_name": r.column_name,
            "transformation_type": r.transformation_type,
            "configuration": r.configuration,
            "enabled": r.enabled,
            "execution_order": r.execution_order,
        }
        for r in sorted(rules, key=lambda item: (item.execution_order, item.name))
    ]
    payload = {
        "workspace_id": str(workspace_id),
        "dataset_id": str(dataset_id),
        "bronze_snapshot_id": bronze_snapshot_id or "none",
        "schema_targets": schema_targets,
        "duplicate_policy": duplicate_policy,
        "rules": canonical_rules,
    }
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
