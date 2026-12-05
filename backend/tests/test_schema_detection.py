"""Unit tests for conservative schema detection across CSV, JSON, and NDJSON."""

from pathlib import Path

from app.services.schema_detector import analyze_file


def test_csv_type_inference_nulls_and_conservative_email_phone(tmp_path: Path) -> None:
    """Infers scalar types, null stats, and avoids Email/Phone on single match."""
    csv_file = tmp_path / "profiles.csv"
    csv_file.write_text(
        "id,score,active,joined_date,event_ts,single_email,emails,phones,label,all_null\n"
        "1,95.5,true,2026-01-15,2026-01-15T10:30:00Z,one@example.com,a@x.com,+14155552671,alpha,\n"
        "2,88.0,false,2026-02-20,2026-02-20T12:00:00Z,not_an_email,b@y.com,+14155552672,beta,\n"
        "3,,true,2026-03-10,2026-03-10T08:15:00Z,,c@z.com,,gamma,\n",
        encoding="utf-8",
    )

    result = analyze_file(file_path=csv_file, file_format="csv", max_sample_values=2)
    by_name = {c.name: c for c in result.columns}

    assert result.total_records == 3
    assert by_name["id"].inferred_type == "Integer"
    assert by_name["score"].inferred_type == "Decimal"
    assert by_name["score"].null_count == 1
    assert by_name["score"].non_null_count == 2
    assert by_name["score"].null_percentage == 33.33
    assert by_name["active"].inferred_type == "Boolean"
    assert by_name["joined_date"].inferred_type == "Date"
    assert by_name["event_ts"].inferred_type == "DateTime"
    assert by_name["single_email"].inferred_type == "String"
    assert by_name["emails"].inferred_type == "Email"
    assert by_name["phones"].inferred_type == "Phone"
    assert by_name["label"].inferred_type == "String"
    assert by_name["all_null"].inferred_type == "Null"
    assert len(by_name["label"].sample_values) == 2


def test_single_email_value_not_classified_as_email(tmp_path: Path) -> None:
    """A column with only one non-null email value must stay String conservatively."""
    csv_file = tmp_path / "single.csv"
    csv_file.write_text("contact\nonly.one@example.com\n", encoding="utf-8")

    result = analyze_file(file_path=csv_file, file_format="csv")
    assert result.columns[0].inferred_type == "String"


def test_json_single_object_and_nested_structures(tmp_path: Path) -> None:
    """Supports single JSON object as 1-record dataset and detects nested JSON/Object."""
    json_file = tmp_path / "single_obj.json"
    json_file.write_text(
        '{"event_id": 101, "meta": {"source": "web"}, "tags": ["a", "b"]}',
        encoding="utf-8",
    )

    result = analyze_file(file_path=json_file, file_format="json")
    by_name = {c.name: c for c in result.columns}

    assert result.total_records == 1
    assert result.schema_consistent is True
    assert by_name["event_id"].inferred_type == "Integer"
    assert by_name["meta"].inferred_type == "JSON/Object"
    assert by_name["tags"].inferred_type == "JSON/Object"


def test_ndjson_inconsistent_records_and_null_accounting(tmp_path: Path) -> None:
    """Detects inconsistent keys across NDJSON lines and tracks missing-key nulls."""
    ndjson_file = tmp_path / "events.ndjson"
    ndjson_file.write_text(
        '{"id": 1, "amount": 10}\n'
        '{"id": 2, "amount": 15.5, "extra": "note"}\n\n'
        '{"id": 3, "amount": 20}\n',
        encoding="utf-8",
    )

    result = analyze_file(file_path=ndjson_file, file_format="ndjson")
    by_name = {c.name: c for c in result.columns}

    assert result.total_records == 3
    assert result.schema_consistent is False
    assert len(result.warnings) == 1
    assert by_name["amount"].inferred_type == "Decimal"
    assert by_name["extra"].null_count == 2
    assert by_name["extra"].non_null_count == 1


def test_bounded_preview_handles_auto_closing_stream() -> None:
    """Preview reader must handle streams (like urllib3 HTTPResponse) that close on EOF."""
    import io
    from app.services.schema_detector import read_bounded_preview

    class AutoClosingStream:
        def __init__(self, data: bytes) -> None:
            self._buf = io.BytesIO(data)
            self.closed = False

        def read(self, amt: int = -1) -> bytes:
            if self.closed:
                raise ValueError("I/O operation on closed file.")
            chunk = self._buf.read(amt)
            if not chunk or len(chunk) < amt:
                self.closed = True
            return chunk

    cols, rows = read_bounded_preview(
        stream=AutoClosingStream(b"\xef\xbb\xbfid,name\n1,Alice\n2,Bob\n"),
        file_format="csv",
        limit=1,
    )
    assert cols == ["id", "name"]
    assert rows == [{"id": "1", "name": "Alice"}]

