# LakeHouseX — Phase 5: Gold Analytical Lakehouse

The Gold layer builds analytics-ready **Apache Iceberg v2** datasets from one or multiple Silver Iceberg tables using configurable, SQL-injection-safe transformation definitions (`gold_transformations`).

---

## 1. Configurable Gold Analytical Features

Gold definitions (`backend/app/lakehouse/gold_engine.py`) compile validated JSON specifications directly into Spark DataFrame operations without raw user SQL or `eval()`:

- **Input Tables & Multi-Table Joins:** Reads 1 or more registered Silver Iceberg tables (`inner`, `left`, `right`, `full` joins on validated keys).
- **Structured Filters:** `==`, `!=`, `>`, `>=`, `<`, `<=`, `is_null`, `is_not_null`, `in`.
- **Grouping & Date Granularity:** Group by raw columns or time buckets (`day`, `week`, `month`, `quarter`, `year`, `month_str`).
- **Allowlisted & Conditional Aggregations:** `count`, `sum`, `avg`, `min`, `max`, `count_distinct`, each supporting optional `condition` predicates.
- **Derived Columns:** `add`, `subtract`, `multiply`, safe zero-guarded `divide`, and `round`.
- **Sorting & Top-N:** Multi-column `order_by` (`asc`/`desc`) and `result_limit` (e.g., top 5 products by revenue).
- **Iceberg Output:** Written to `gold_ws_<workspace_id_hex>.gold_<output_table_name>` (`format-version=2`) in `lakehousex-lakehouse` with snapshot idempotency keyed by input Silver snapshot IDs.

---

## 2. Gold APIs (`/api/v1/gold`)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/gold/transformations` | Register a configurable Gold analytical definition |
| `GET` | `/api/v1/gold/transformations` | List workspace Gold configurations |
| `POST` | `/api/v1/gold/transformations/{transformation_id}/execute` | Execute Gold Spark job & persist Iceberg Gold table |
| `GET` | `/api/v1/gold/tables` | List Gold Iceberg tables |
| `GET` | `/api/v1/gold/tables/{table_id}` | Get Gold metadata, snapshot ID & schema |
| `GET` | `/api/v1/gold/tables/{table_id}/preview` | Bounded read directly from Gold Iceberg table |
