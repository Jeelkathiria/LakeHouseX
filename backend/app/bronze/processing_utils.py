"""Deterministic identifier sanitization and collision-safe column helpers."""

import hashlib
import re
import uuid

BRONZE_RESERVED_COLUMNS: tuple[str, ...] = (
    "_lhx_record_id",
    "_lhx_dataset_id",
    "_lhx_workspace_id",
    "_lhx_ingestion_job_id",
    "_lhx_ingested_at",
    "_lhx_source_file",
    "_lhx_source_checksum",
    "_lhx_schema_version",
)

_NON_IDENT_RE = re.compile(r"[^a-z0-9_]+")
_MULTI_UNDERSCORE_RE = re.compile(r"_+")


def sanitize_identifier(raw: str, *, max_length: int = 100) -> str:
    """Convert an arbitrary string into a deterministic, SQL-safe Iceberg identifier."""
    cleaned = _NON_IDENT_RE.sub("_", (raw or "").strip().lower())
    cleaned = _MULTI_UNDERSCORE_RE.sub("_", cleaned).strip("_")
    if not cleaned:
        cleaned = "dataset"
    if cleaned[0].isdigit():
        cleaned = f"t_{cleaned}"
    if len(cleaned) > max_length:
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
        cleaned = f"{cleaned[: max_length - 9].rstrip('_')}_{digest}"
    return cleaned


def build_workspace_namespace(workspace_id: uuid.UUID) -> str:
    """Return isolated Iceberg namespace name for a workspace."""
    return f"bronze_ws_{workspace_id.hex}"


def build_bronze_table_name(dataset_name: str, dataset_id: uuid.UUID) -> str:
    """Return deterministic, collision-safe Iceberg Bronze table name."""
    base = sanitize_identifier(dataset_name, max_length=80)
    return f"{base}_{dataset_id.hex[:8]}"


def resolve_source_column_names(raw_columns: list[str]) -> tuple[list[str], dict[str, str]]:
    """
    Preserve all user columns while avoiding collisions with `_lhx_*` technical columns
    or duplicate header names inside Spark DataFrames.

    Returns (resolved_column_names, rename_notes).
    """
    reserved = set(BRONZE_RESERVED_COLUMNS)
    seen: set[str] = set()
    resolved: list[str] = []
    notes: dict[str, str] = {}

    for idx, col_name in enumerate(raw_columns):
        candidate = col_name
        if candidate in reserved or candidate.startswith("_lhx_"):
            candidate = f"_src{candidate}"
            notes[col_name] = candidate
        if candidate in seen:
            base = candidate
            suffix_idx = 2
            while f"{base}_{suffix_idx}" in seen or f"{base}_{suffix_idx}" in reserved:
                suffix_idx += 1
            candidate = f"{base}_{suffix_idx}"
            notes[f"{col_name}[col_{idx}]"] = candidate
        seen.add(candidate)
        resolved.append(candidate)

    return resolved, notes
