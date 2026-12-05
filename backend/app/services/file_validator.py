"""Streaming upload validation, filename sanitization, and SHA-256 hashing."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import tempfile
from typing import Optional

from fastapi import UploadFile

from app.core.exceptions import FileValidationError, PayloadTooLargeError

SUPPORTED_FORMATS: dict[str, tuple[str, str]] = {
    ".csv": ("csv", "text/csv"),
    ".json": ("json", "application/json"),
    ".ndjson": ("ndjson", "application/x-ndjson"),
}

_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(slots=True)
class ValidatedTempUpload:
    """Result of streaming an uploaded file to a bounded temporary file."""

    original_filename: str
    safe_filename: str
    file_format: str
    content_type: str
    file_size_bytes: int
    content_checksum: str
    temp_path: Path


def sanitize_filename(raw_filename: Optional[str]) -> str:
    """Return a safe basename without directory traversal or control characters."""
    if not raw_filename or not raw_filename.strip():
        raise FileValidationError("Uploaded file must have a valid filename.")

    if "\x00" in raw_filename:
        raise FileValidationError("Filename contains invalid null bytes.")

    # Normalize Windows or POSIX separators before extracting basename
    normalized_path = raw_filename.replace("\\", "/")
    basename = Path(normalized_path).name.strip()
    if not basename or basename in {".", ".."}:
        raise FileValidationError("Uploaded filename is invalid.")

    stem = Path(basename).stem
    suffix = Path(basename).suffix.lower()

    clean_stem = _UNSAFE_FILENAME_CHARS.sub("_", stem).strip("._") or "dataset"
    clean_stem = clean_stem[:160]
    return f"{clean_stem}{suffix}"


def detect_file_format(filename: str) -> tuple[str, str]:
    """Validate file extension independent of client-supplied MIME types."""
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_FORMATS:
        raise FileValidationError(
            f"Unsupported file extension '{suffix or '(none)'}'. Supported formats: CSV, JSON, NDJSON."
        )
    return SUPPORTED_FORMATS[suffix]


async def stream_upload_to_tempfile(
    *,
    upload_file: UploadFile,
    max_size_bytes: int,
    chunk_size_bytes: int,
) -> ValidatedTempUpload:
    """Stream upload chunks to a temporary file while computing SHA-256 and enforcing limits."""
    raw_name = upload_file.filename
    safe_name = sanitize_filename(raw_name)
    file_format, canonical_mime = detect_file_format(safe_name)

    hasher = hashlib.sha256()
    total_bytes = 0
    suffix = Path(safe_name).suffix.lower()

    temp_file = tempfile.NamedTemporaryFile(
        mode="wb",
        suffix=suffix,
        prefix="lhx_ingest_",
        delete=False,
    )
    temp_path = Path(temp_file.name)

    try:
        while True:
            chunk = await upload_file.read(chunk_size_bytes)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > max_size_bytes:
                raise PayloadTooLargeError(
                    f"Uploaded file exceeds maximum allowed size of {max_size_bytes} bytes.",
                    details={"max_size_bytes": max_size_bytes},
                )
            hasher.update(chunk)
            temp_file.write(chunk)

        temp_file.flush()
    except Exception:
        temp_file.close()
        temp_path.unlink(missing_ok=True)
        raise
    else:
        temp_file.close()

    if total_bytes == 0:
        temp_path.unlink(missing_ok=True)
        raise FileValidationError("Uploaded file is empty.")

    return ValidatedTempUpload(
        original_filename=Path(raw_name.replace("\\", "/")).name if raw_name else safe_name,
        safe_filename=safe_name,
        file_format=file_format,
        content_type=canonical_mime,
        file_size_bytes=total_bytes,
        content_checksum=hasher.hexdigest(),
        temp_path=temp_path,
    )
