"""Unit tests for file validation, streaming temp storage, and format checks."""

import io
from pathlib import Path

import pytest
from starlette.datastructures import UploadFile

from app.core.exceptions import FileValidationError, PayloadTooLargeError
from app.services.file_validator import sanitize_filename, stream_upload_to_tempfile
from app.services.schema_detector import analyze_file


def test_sanitize_filename_prevents_traversal() -> None:
    """Directory paths and unsafe characters are stripped from uploaded filenames."""
    assert sanitize_filename("../../etc/orders 2026.csv") == "orders_2026.csv"
    assert sanitize_filename("C:\\fakepath\\events.ndjson") == "events.ndjson"

    with pytest.raises(FileValidationError):
        sanitize_filename("   ")

    with pytest.raises(FileValidationError):
        sanitize_filename("bad\x00name.csv")


@pytest.mark.anyio
async def test_stream_upload_rejects_empty_and_oversized_and_unsupported() -> None:
    """Streaming validator rejects empty, unsupported, and oversized uploads cleanly."""
    empty_upload = UploadFile(filename="empty.csv", file=io.BytesIO(b""))
    with pytest.raises(FileValidationError, match="empty"):
        await stream_upload_to_tempfile(
            upload_file=empty_upload,
            max_size_bytes=1024,
            chunk_size_bytes=256,
        )

    unsupported = UploadFile(filename="notes.txt", file=io.BytesIO(b"hello"))
    with pytest.raises(FileValidationError, match="Unsupported file extension"):
        await stream_upload_to_tempfile(
            upload_file=unsupported,
            max_size_bytes=1024,
            chunk_size_bytes=256,
        )

    oversized = UploadFile(filename="big.csv", file=io.BytesIO(b"a,b\n" * 200))
    with pytest.raises(PayloadTooLargeError):
        await stream_upload_to_tempfile(
            upload_file=oversized,
            max_size_bytes=50,
            chunk_size_bytes=16,
        )


@pytest.mark.anyio
async def test_valid_csv_with_utf8_bom_quoted_fields_and_duplicate_columns(tmp_path: Path) -> None:
    """Validates UTF-8 BOM, quoted commas, escaped quotes, and duplicate column tracking."""
    csv_bytes = (
        "\ufeffid,name,name,notes\n"
        '1,"Patel, Aarav","Alias ""A""","Line ok"\n'
        '2,"Lin, Maya","Alias B","Second"\n'
    ).encode("utf-8")

    upload = UploadFile(
        filename="bom_test.csv",
        file=io.BytesIO(csv_bytes),
        headers={"content-type": "application/octet-stream"},
    )
    validated = await stream_upload_to_tempfile(
        upload_file=upload,
        max_size_bytes=10_000,
        chunk_size_bytes=128,
    )
    try:
        assert validated.file_format == "csv"
        result = analyze_file(file_path=validated.temp_path, file_format="csv")
        assert result.total_records == 2
        assert result.duplicate_columns == ["name"]
        assert len(result.warnings) == 1
        assert result.columns[1].sample_values[0] == "Patel, Aarav"
        assert result.columns[2].sample_values[0] == 'Alias "A"'
    finally:
        validated.temp_path.unlink(missing_ok=True)


def test_malformed_csv_json_and_ndjson_rejected(tmp_path: Path) -> None:
    """Malformed CSV, JSON, and NDJSON inputs raise structured FileValidationError."""
    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("a,b\n1,2,3\n", encoding="utf-8")
    with pytest.raises(FileValidationError, match="Malformed CSV at line 2"):
        analyze_file(file_path=bad_csv, file_format="csv")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text('{"a": 1,}', encoding="utf-8")
    with pytest.raises(FileValidationError, match="Malformed JSON"):
        analyze_file(file_path=bad_json, file_format="json")

    empty_json_arr = tmp_path / "empty_arr.json"
    empty_json_arr.write_text("[]", encoding="utf-8")
    with pytest.raises(FileValidationError, match="cannot be empty"):
        analyze_file(file_path=empty_json_arr, file_format="json")

    bad_ndjson = tmp_path / "bad.ndjson"
    bad_ndjson.write_text('{"ok": 1}\n{not_json}\n', encoding="utf-8")
    with pytest.raises(FileValidationError, match="Malformed NDJSON at line 2"):
        analyze_file(file_path=bad_ndjson, file_format="ndjson")
