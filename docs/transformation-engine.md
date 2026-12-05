# LakeHouseX — Phase 4: PySpark Transformation Engine

The Phase 4 PySpark Transformation Engine reads Apache Iceberg **Bronze** tables safely via Spark Connect (`sc://localhost:15002`), enforces target schemas without silent data corruption, executes configurable ordered cleaning & validation rules, quarantines invalid records with full original payloads, and computes exact reconciled Spark metrics.

---

## 1. Engine Architecture

- **Bronze Reader (`backend/app/transformations/bronze_reader.py`):** Loads the Bronze Iceberg table read-only (`spark.table(...)`), never modifies Bronze data/metadata, captures `current_snapshot_id`, and checks expected vs. missing/unexpected business columns.
- **Schema Enforcer (`backend/app/transformations/schema_enforcer.py`):** Supports `String`, `Integer`, `Long`, `Decimal`, `Float`, `Double`, `Boolean`, `Date`, `Timestamp`, `Email`, `Phone`, and `JSON/Object`. Uses Spark 4.0 ANSI-safe `try_cast(...)` + regex-guarded date parsing so bad inputs never crash Spark jobs or silently corrupt values.
- **Cleaning & Validation Operations (`backend/app/transformations/cleaning_ops.py`):**
  - `trim` — Trims whitespace (preserving `NULL`, optional blank-to-null)
  - `replace_null` — Replaces `NULL` / whitespace with configured defaults
  - `cast_type` — Safe schema casting with `on_error`: `"reject"`, `"preserve"`, or `"warn"`
  - `normalize_date` — Multi-format `Date` / `Timestamp` parsing & optional output formatting
  - `validate_email` — Regex email validation + lowercase normalization
  - `validate_phone` — Phone punctuation stripping + format check (`^+?[0-9]{7,15}$`)
  - `validate_range` — Safe numeric `[min_value, max_value]` validation
  - `validate_not_null` — Required field check
  - `validate_columns` — Missing/unexpected column detection (`strict` or tolerant backfill)
  - `drop_empty_rows` — Flags rows whose business columns are all empty
  - `deduplicate` — Window-based duplicate detection on business keys (`retain`, `remove`, or `reject`); **never drops business duplicates without an explicit rule**
  - `rename_column` / `drop_columns` — Explicit column mapping (protects `_lhx_*` lineage columns)
- **Original Payload Preservation & Reconciliation:** Before mutating any column, the engine serializes original business fields into `_lhx_raw_json`. Every rejected row keeps its intact original Bronze JSON record, failed column, rule name, and rejection reason. Spark aggregates enforce `input_records == processed_records + rejected_records + duplicates_removed`.

---

## 2. Transformation APIs (`/api/v1/transformations`)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/transformations/rules` | Create workspace/dataset reusable rule |
| `GET` | `/api/v1/transformations/rules` | List ordered transformation rules |
| `PATCH` | `/api/v1/transformations/rules/{rule_id}` | Update rule config, enabled flag, or order |
| `DELETE` | `/api/v1/transformations/rules/{rule_id}` | Delete configured rule |
| `POST` | `/api/v1/transformations/execute/{dataset_id}` | Execute engine (inline or DB rules; idempotent by Bronze snapshot + canonical rules) |
| `GET` | `/api/v1/transformations` | List transformation execution runs |
| `GET` | `/api/v1/transformations/{run_id}` | Get run metadata, rule snapshot & metrics |
| `GET` | `/api/v1/transformations/{run_id}/metrics` | Get reconciled Spark metrics |
| `GET` | `/api/v1/transformations/{run_id}/rejected-records` | Paginated rejected records & original payloads |
| `GET` | `/api/v1/transformations/{run_id}/preview` | Bounded preview of valid transformed rows |
| `POST` | `/api/v1/transformations/{run_id}/retry` | Retry run using saved configuration snapshot |
