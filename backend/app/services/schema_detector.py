"""Reusable, framework-independent schema detection and bounded preview service."""

import codecs
import csv
from dataclasses import dataclass, field
from datetime import date, datetime
import json
from pathlib import Path
import re
from typing import Any, Iterable, Iterator

from app.core.exceptions import FileValidationError

_INT_RE = re.compile(r"^-?(0|[1-9]\d*)$")
_DECIMAL_RE = re.compile(r"^-?(0|[1-9]\d*)\.\d+$")
_BOOL_STRINGS = {"true", "false"}
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_PHONE_RE = re.compile(r"^\+?[1-9]\d{6,14}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$")


@dataclass(slots=True)
class ColumnSchemaProfile:
    """Inferred metadata profile for a single dataset column."""

    name: str
    inferred_type: str
    total_records: int
    null_count: int
    non_null_count: int
    null_percentage: float
    sample_values: list[Any] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize column profile to JSON-safe dictionary."""
        return {
            "name": self.name,
            "inferred_type": self.inferred_type,
            "total_records": self.total_records,
            "null_count": self.null_count,
            "non_null_count": self.non_null_count,
            "null_percentage": self.null_percentage,
            "sample_values": self.sample_values,
        }


@dataclass(slots=True)
class SchemaDetectionResult:
    """Complete dataset schema detection report."""

    file_format: str
    total_records: int
    columns: list[ColumnSchemaProfile]
    duplicate_columns: list[str]
    schema_consistent: bool
    warnings: list[str]

    def to_metadata_dict(self) -> dict[str, Any]:
        """Serialize schema detection output for PostgreSQL JSONB persistence."""
        return {
            "file_format": self.file_format,
            "total_records": self.total_records,
            "column_count": len(self.columns),
            "columns": [col.to_dict() for col in self.columns],
            "duplicate_columns": self.duplicate_columns,
            "schema_consistent": self.schema_consistent,
            "warnings": self.warnings,
        }


class _ColumnAccumulator:
    """Incremental statistics and conservative type tracker for a single column."""

    def __init__(self, name: str, max_samples: int) -> None:
        self.name = name
        self.max_samples = max_samples
        self.total_records = 0
        self.null_count = 0
        self.non_null_count = 0
        self.observed_kinds: set[str] = set()
        self.sample_values: list[Any] = []
        self._seen_sample_reprs: set[str] = set()

    def observe(self, value: Any) -> None:
        """Observe one record value for this column."""
        self.total_records += 1
        if _is_null_value(value):
            self.null_count += 1
            return

        self.non_null_count += 1
        kind = _classify_scalar_value(value)
        self.observed_kinds.add(kind)

        if len(self.sample_values) < self.max_samples:
            sample = value.strip() if isinstance(value, str) else value
            key = repr(sample)
            if key not in self._seen_sample_reprs:
                self._seen_sample_reprs.add(key)
                self.sample_values.append(sample)

    def finalize(self, total_records: int) -> ColumnSchemaProfile:
        """Compute final conservative inferred type and null statistics."""
        # Account for records where key was absent (e.g., inconsistent JSON/NDJSON)
        missing = max(0, total_records - self.total_records)
        effective_total = self.total_records + missing
        effective_nulls = self.null_count + missing
        null_pct = (
            round((effective_nulls / effective_total) * 100.0, 2)
            if effective_total > 0
            else 0.0
        )
        inferred = _resolve_column_type(self.observed_kinds, self.non_null_count)
        return ColumnSchemaProfile(
            name=self.name,
            inferred_type=inferred,
            total_records=effective_total,
            null_count=effective_nulls,
            non_null_count=self.non_null_count,
            null_percentage=null_pct,
            sample_values=self.sample_values,
        )


def _is_null_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def _classify_scalar_value(value: Any) -> str:
    """Classify a single non-null value conservatively."""
    if isinstance(value, (dict, list)):
        return "JSON/Object"
    if isinstance(value, bool):
        return "Boolean"
    if isinstance(value, int):
        return "Integer"
    if isinstance(value, float):
        return "Decimal"

    text = str(value).strip()
    lower = text.lower()
    if lower in _BOOL_STRINGS:
        return "Boolean"
    if _INT_RE.match(text):
        return "Integer"
    if _DECIMAL_RE.match(text):
        return "Decimal"
    if _DATE_RE.match(text):
        try:
            date.fromisoformat(text)
            return "Date"
        except ValueError:
            pass
    if _DATETIME_RE.match(text):
        try:
            datetime.fromisoformat(text.replace("Z", "+00:00"))
            return "DateTime"
        except ValueError:
            pass
    if _EMAIL_RE.match(text):
        return "Email"
    cleaned_phone = re.sub(r"[\s().-]", "", text)
    if _PHONE_RE.match(cleaned_phone):
        return "Phone"
    return "String"


def _resolve_column_type(observed_kinds: set[str], non_null_count: int) -> str:
    """Conservatively reconcile observed value kinds into one column type."""
    if not observed_kinds:
        return "Null"
    if len(observed_kinds) == 1:
        only_kind = next(iter(observed_kinds))
        # Do not classify Email or Phone from a single matching value
        if only_kind in {"Email", "Phone"} and non_null_count < 2:
            return "String"
        return only_kind

    if observed_kinds == {"Integer", "Decimal"}:
        return "Decimal"
    if observed_kinds == {"Date", "DateTime"}:
        return "DateTime"
    if "JSON/Object" in observed_kinds:
        return "JSON/Object"
    return "String"


def analyze_file(
    *,
    file_path: Path,
    file_format: str,
    max_sample_values: int = 5,
) -> SchemaDetectionResult:
    """Validate content and detect schema metadata for a CSV, JSON, or NDJSON file."""
    fmt = file_format.lower()
    if fmt == "csv":
        return _analyze_csv(file_path, max_sample_values)
    if fmt == "json":
        return _analyze_json(file_path, max_sample_values)
    if fmt == "ndjson":
        return _analyze_ndjson(file_path, max_sample_values)
    raise FileValidationError(f"Unsupported file format '{file_format}'.")


def _analyze_csv(file_path: Path, max_sample_values: int) -> SchemaDetectionResult:
    warnings: list[str] = []
    try:
        with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            try:
                raw_header = next(reader)
            except StopIteration as exc:
                raise FileValidationError("CSV file contains no header row or data.") from exc

            headers = [col.strip() for col in raw_header]
            if not headers or all(h == "" for h in headers):
                raise FileValidationError("CSV header row cannot be empty.")

            if any(h == "" for h in headers):
                raise FileValidationError("CSV header contains blank column names.")

            seen_headers: set[str] = set()
            duplicate_columns: list[str] = []
            for h in headers:
                if h in seen_headers and h not in duplicate_columns:
                    duplicate_columns.append(h)
                seen_headers.add(h)

            if duplicate_columns:
                warnings.append(
                    f"Duplicate column names detected: {', '.join(duplicate_columns)}"
                )

            accumulators = [
                _ColumnAccumulator(name=col_name, max_samples=max_sample_values)
                for col_name in headers
            ]

            total_records = 0
            expected_len = len(headers)
            for row_idx, row in enumerate(reader, start=2):
                # Skip completely empty trailing lines
                if not row:
                    continue
                if len(row) != expected_len:
                    raise FileValidationError(
                        f"Malformed CSV at line {row_idx}: expected {expected_len} columns, found {len(row)}.",
                        details={"line": row_idx, "expected_columns": expected_len, "actual_columns": len(row)},
                    )
                total_records += 1
                for col_idx, cell in enumerate(row):
                    accumulators[col_idx].observe(cell)

    except UnicodeDecodeError as exc:
        raise FileValidationError("CSV file must be valid UTF-8 encoded text.") from exc
    except csv.Error as exc:
        raise FileValidationError(f"Malformed CSV content: {exc}") from exc

    if total_records == 0:
        warnings.append("CSV file contains headers only and zero data records.")

    return SchemaDetectionResult(
        file_format="csv",
        total_records=total_records,
        columns=[acc.finalize(total_records) for acc in accumulators],
        duplicate_columns=duplicate_columns,
        schema_consistent=True,
        warnings=warnings,
    )


def _analyze_records_collection(
    *,
    records: Iterable[dict[str, Any]],
    file_format: str,
    max_sample_values: int,
) -> SchemaDetectionResult:
    accumulators: dict[str, _ColumnAccumulator] = {}
    ordered_columns: list[str] = []
    first_key_set: set[str] | None = None
    schema_consistent = True
    inconsistent_count = 0
    total_records = 0
    warnings: list[str] = []

    for record in records:
        total_records += 1
        record_keys = set(record.keys())
        if first_key_set is None:
            first_key_set = record_keys
        elif record_keys != first_key_set:
            schema_consistent = False
            inconsistent_count += 1

        for key, value in record.items():
            if key not in accumulators:
                accumulators[key] = _ColumnAccumulator(name=key, max_samples=max_sample_values)
                ordered_columns.append(key)
            accumulators[key].observe(value)

    if total_records == 0:
        raise FileValidationError(f"{file_format.upper()} file contains no records.")

    if not schema_consistent:
        warnings.append(
            f"Inconsistent record keys detected across {inconsistent_count} record(s)."
        )

    return SchemaDetectionResult(
        file_format=file_format,
        total_records=total_records,
        columns=[accumulators[col].finalize(total_records) for col in ordered_columns],
        duplicate_columns=[],
        schema_consistent=schema_consistent,
        warnings=warnings,
    )


def _analyze_json(file_path: Path, max_sample_values: int) -> SchemaDetectionResult:
    try:
        with file_path.open("r", encoding="utf-8-sig") as handle:
            parsed = json.load(handle)
    except UnicodeDecodeError as exc:
        raise FileValidationError("JSON file must be valid UTF-8 encoded text.") from exc
    except json.JSONDecodeError as exc:
        raise FileValidationError(
            f"Malformed JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}.",
            details={"line": exc.lineno, "column": exc.colno},
        ) from exc

    if isinstance(parsed, dict):
        records = [parsed]
    elif isinstance(parsed, list):
        if len(parsed) == 0:
            raise FileValidationError("JSON array cannot be empty.")
        for idx, item in enumerate(parsed):
            if not isinstance(item, dict):
                raise FileValidationError(
                    f"Malformed JSON dataset: element at index {idx} must be a JSON object.",
                    details={"index": idx},
                )
        records = parsed
    else:
        raise FileValidationError(
            "JSON root must be an array of objects or a single JSON object."
        )

    return _analyze_records_collection(
        records=records,
        file_format="json",
        max_sample_values=max_sample_values,
    )


def _analyze_ndjson(file_path: Path, max_sample_values: int) -> SchemaDetectionResult:
    def _iter_ndjson_objects() -> Iterable[dict[str, Any]]:
        try:
            with file_path.open("r", encoding="utf-8-sig") as handle:
                for line_no, raw_line in enumerate(handle, start=1):
                    stripped = raw_line.strip()
                    if not stripped:
                        continue
                    try:
                        obj = json.loads(stripped)
                    except json.JSONDecodeError as exc:
                        raise FileValidationError(
                            f"Malformed NDJSON at line {line_no}: {exc.msg}.",
                            details={"line": line_no, "column": exc.colno},
                        ) from exc
                    if not isinstance(obj, dict):
                        raise FileValidationError(
                            f"Malformed NDJSON at line {line_no}: each line must be a JSON object.",
                            details={"line": line_no},
                        )
                    yield obj
        except UnicodeDecodeError as exc:
            raise FileValidationError("NDJSON file must be valid UTF-8 encoded text.") from exc

    return _analyze_records_collection(
        records=_iter_ndjson_objects(),
        file_format="ndjson",
        max_sample_values=max_sample_values,
    )


def _iter_stream_lines(stream: Any, chunk_size: int = 65536) -> Iterator[str]:
    """Incrementally decode UTF-8-SIG lines without failing if stream auto-closes on EOF."""
    decoder = codecs.getincrementaldecoder("utf-8-sig")()
    buffer = ""

    while True:
        chunk = b"" if getattr(stream, "closed", False) else stream.read(chunk_size)
        if not chunk:
            tail = decoder.decode(b"", final=True)
            if tail:
                buffer += tail
            if buffer:
                yield buffer
            break
        buffer += decoder.decode(chunk, final=False)
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            yield line + "\n"


def _read_stream_text(stream: Any, chunk_size: int = 65536) -> str:
    """Read full UTF-8-SIG text safely from an HTTPResponse or BytesIO stream."""
    decoder = codecs.getincrementaldecoder("utf-8-sig")()
    parts: list[str] = []
    while True:
        chunk = b"" if getattr(stream, "closed", False) else stream.read(chunk_size)
        if not chunk:
            tail = decoder.decode(b"", final=True)
            if tail:
                parts.append(tail)
            break
        parts.append(decoder.decode(chunk, final=False))
    return "".join(parts)


def read_bounded_preview(
    *,
    stream: Any,
    file_format: str,
    limit: int,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Read up to `limit` records from a binary object stream without unbounded buffering."""
    fmt = file_format.lower()

    if fmt == "csv":
        reader = csv.reader(_iter_stream_lines(stream))
        try:
            raw_header = next(reader)
        except StopIteration:
            return [], []
        headers = [col.strip() for col in raw_header]
        rows: list[dict[str, Any]] = []
        for row in reader:
            if not row:
                continue
            record: dict[str, Any] = {}
            for idx, col_name in enumerate(headers):
                key = col_name
                if key in record:
                    key = f"{col_name}_{idx}"
                record[key] = row[idx] if idx < len(row) else None
            rows.append(record)
            if len(rows) >= limit:
                break
        return list(rows[0].keys()) if rows else headers, rows

    if fmt == "ndjson":
        rows = []
        col_set: list[str] = []
        for raw_line in _iter_stream_lines(stream):
            stripped = raw_line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                for key in obj:
                    if key not in col_set:
                        col_set.append(key)
                rows.append(obj)
                if len(rows) >= limit:
                    break
        return col_set, rows

    if fmt == "json":
        parsed = json.loads(_read_stream_text(stream))
        records = [parsed] if isinstance(parsed, dict) else parsed[:limit]
        col_set = []
        for rec in records:
            if isinstance(rec, dict):
                for key in rec:
                    if key not in col_set:
                        col_set.append(key)
        return col_set, [r for r in records if isinstance(r, dict)]

    raise FileValidationError(f"Unsupported file format '{file_format}'.")
