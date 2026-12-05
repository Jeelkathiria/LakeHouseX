# LakeHouseX — Phase 5: Silver Lakehouse & Rejected Quarantine

The Silver layer stores cleaned, schema-validated, lineage-tracked **Apache Iceberg v2** tables in MinIO (`lakehousex-lakehouse`), while isolating rejected rows cleanly in dedicated Iceberg rejected tables and queryable PostgreSQL metadata (`rejected_record_metadata`).

---

## 1. Silver & Rejected Iceberg Naming Conventions

- **Catalog:** `lhx_bronze` (PostgreSQL `JdbcCatalog` schema `iceberg_catalog`, `S3FileIO` -> `s3://lakehousex-lakehouse/warehouse`)
- **Silver Namespace:** `silver_ws_<workspace_id_hex>` | **Table:** `silver_<dataset_slug>_<dataset_id_hex8>`
- **Rejected Namespace:** `rejected_ws_<workspace_id_hex>` | **Table:** `rejected_<dataset_slug>_<dataset_id_hex8>`

### Silver Technical Lineage Columns
- `_lhx_record_id`
- `_lhx_dataset_id`
- `_lhx_workspace_id`
- `_lhx_transformation_run_id`
- `_lhx_processed_at`
- `_lhx_source_snapshot_id`

Redundant Bronze-only ingestion metadata columns are pruned cleanly in Silver while full original rejected records remain preserved in the Rejected Iceberg table and PostgreSQL `rejected_record_metadata`.

---

## 2. Repeatability & Failure Safety

- By default, `POST /api/v1/silver/process/{dataset_id}` executes the Phase 4 transformation engine in one pass and writes valid + rejected Iceberg tables via `createOrReplace()` (`format-version = 2`), tracking snapshot IDs (`current_snapshot_id`, `rejected_snapshot_id`).
- Identical Bronze snapshot + transformation rules return `idempotent_hit: true` without duplicating Spark writes.

---

## 3. Silver Endpoints (`/api/v1/silver`)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/silver/process/{dataset_id}` | Transform Bronze & commit Silver + Rejected Iceberg tables |
| `GET` | `/api/v1/silver/tables` | List Silver Iceberg tables (`workspace_id`, `search`, pagination) |
| `GET` | `/api/v1/silver/tables/{table_id}` | Get Silver metadata, Iceberg snapshot ID & schema |
| `GET` | `/api/v1/silver/tables/{table_id}/preview` | Bounded read directly from Silver Iceberg table |
| `GET` | `/api/v1/silver/rejected-records` | Query quarantined rejected records across runs |
