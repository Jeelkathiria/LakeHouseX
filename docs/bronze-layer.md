# LakeHouseX — Phase 3: Bronze Data Lakehouse Layer

The Bronze layer transforms raw ingested files (`CSV`, `JSON`, `NDJSON`) stored in MinIO (`lakehousex-raw`) into queryable, snapshot-versioned **Apache Iceberg v2** tables stored in MinIO (`lakehousex-lakehouse`), orchestrated by FastAPI and tracked in PostgreSQL.

---

## 1. Architecture & Data Flow

```text
Phase 2 Raw Storage                     Spark Compute Engine                    Bronze Iceberg Lakehouse
───────────────────                     ────────────────────                    ────────────────────────
MinIO (lakehousex-raw)                  Docker: lakehousex-spark-connect        MinIO (lakehousex-lakehouse)
workspaces/{ws}/datasets/{ds}/original  Apache Spark 4.0.0 (Java 17)     ───►   s3://lakehousex-lakehouse/warehouse/
         │                              Iceberg Runtime 1.12.0 + S3FileIO         ├── .../data/*.parquet
         │ stream raw bytes             PostgreSQL JdbcCatalog                    ├── .../metadata/*.metadata.json
         ▼                                       ▲                                └── .../metadata/snap-*.avro
FastAPI + BronzeSparkService                     │ sc://localhost:15002 (gRPC)
  stages temp copy in                            │
  ./data/bronze_staging ─────────────────────────┘
         │
         ▼
PostgreSQL Metadata (`public.bronze_tables`, `public.bronze_processing`, `iceberg_catalog.iceberg_tables`)
```

---

## 2. Java, Spark & Hadoop Runtime Compatibility

- **PySpark Client**: `pyspark[connect]==4.0.5` inside `backend/.venv`.
- **Spark Runtime Container**: `apache/spark:4.0.0-scala2.13-java17-python3-ubuntu` running `SparkConnectServer` on port `15002` with Java `17.0.15`.
- **Why Spark Connect + Docker**:
  - Windows hosts without Hadoop `winutils.exe` fail local embedded `SparkContext` startup (`HADOOP_HOME and hadoop.home.dir are unset`), and host JDKs newer than Java 17/21 can break Spark JVM internals.
  - Running `lakehousex-spark-connect` in Docker provides a clean Linux Java 17 runtime with Iceberg `1.12.0` JARs cached in the `spark_ivy_cache` volume, while keeping FastAPI (`uvicorn`) and `pytest` fast on the host virtual environment.
  - When `SPARK_CONNECT_URL` is unset/empty (e.g., inside a Linux container), `SparkSessionManager` automatically falls back to `local[*]`.

---

## 3. Apache Iceberg Catalog & Storage Configuration

LakeHouseX configures Iceberg **exclusively with `S3FileIO`** (`org.apache.iceberg.aws.s3.S3FileIO`) rather than mixing Hadoop `S3AFileSystem`:

| Setting | Value / Behavior |
| --- | --- |
| Catalog Name | `lhx_bronze` (`ICEBERG_CATALOG_NAME`) |
| Catalog Type | `jdbc` (`org.apache.iceberg.jdbc.JdbcCatalog`, `ICEBERG_CATALOG_TYPE`) |
| PostgreSQL Schema | `iceberg_catalog` (isolated from Alembic-managed `public` schema) |
| Warehouse URI | `s3://lakehousex-lakehouse/warehouse` |
| FileIO Implementation | `org.apache.iceberg.aws.s3.S3FileIO` |
| MinIO Endpoint (inside Compose) | `http://minio:9000` (`SPARK_ICEBERG_S3_ENDPOINT`) |
| Path-Style Access | `true` |
| Iceberg Format Version | `2` (`format-version = 2`) |

> Why `jdbc` instead of `hadoop` catalog? Iceberg's `HadoopCatalog` requires a Hadoop `FileSystem` implementation (`s3a://`) and rejects `s3://` URIs in `Util.getFs()`, whereas `JdbcCatalog` operates natively with `S3FileIO` (`s3://`) and persists catalog table pointers reliably in PostgreSQL.

---

## 4. Data Fidelity & Technical Metadata Columns

Bronze tables preserve all source records, business duplicates, and `NULL` values faithfully without business cleaning or filtering. Every Bronze record receives 8 technical lineage columns:

- `_lhx_record_id` — unique UUID per record
- `_lhx_dataset_id` — Phase 2 `Dataset` UUID
- `_lhx_workspace_id` — tenant/workspace UUID
- `_lhx_ingestion_job_id` — Phase 2 `IngestionJob` UUID
- `_lhx_ingested_at` — UTC ingestion timestamp
- `_lhx_source_file` — original filename
- `_lhx_source_checksum` — SHA-256 checksum of source file
- `_lhx_schema_version` — Bronze schema version integer

If a source dataset already contains a column starting with `_lhx_` or duplicate header names, `resolve_source_column_names()` deterministically prefixes/renames only the colliding source column (e.g. `_src_lhx_record_id`, `amount_2`) so no source data is lost.

---

## 5. Idempotency, Retries & Snapshots

- Each processing attempt creates a `bronze_processing` record tracking `PENDING` → `RUNNING` → `COMPLETED` / `FAILED`, `records_read`, `records_written`, `snapshot_id`, `duration_ms`, `retry_count`, and `error_message`.
- Calling `POST /api/v1/bronze/process/{dataset_id}` for an `(workspace_id, dataset_id, ingestion_job_id)` that already has a `COMPLETED` run returns the existing completed result with `idempotent_hit: true` without duplicating Spark writes.
- Passing `{"reprocess": true}` explicitly executes a new Bronze run, appends records safely into Iceberg, generates a new Iceberg snapshot ID, and updates `bronze_tables.current_snapshot_id` and `record_count`.
- Concurrent triggers while a run is `PENDING` or `RUNNING` return `HTTP 409 Conflict`.

---

## 6. Running & API Usage (Windows PowerShell)

### Start Infrastructure
```powershell
docker compose up -d minio spark-connect
```

### Apply Database Migrations & Start FastAPI
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

### API Endpoints
- `POST /api/v1/bronze/process/{dataset_id}` — Trigger Bronze processing (optional JSON body: `{"ingestion_job_id": "...", "reprocess": false}`)
- `GET /api/v1/bronze/tables` — List Bronze Iceberg tables (`workspace_id`, `search`, pagination)
- `GET /api/v1/bronze/tables/{table_id}` — Inspect Bronze table metadata and Spark/Iceberg schema
- `GET /api/v1/bronze/tables/{table_id}/preview?limit=20&offset=0` — Query bounded records directly from Iceberg
- `GET /api/v1/bronze/processing` — List Bronze processing runs (`workspace_id`, `dataset_id`, `status`, pagination)
- `GET /api/v1/bronze/processing/{processing_id}` — Inspect single Bronze processing run

### Troubleshooting
- **503 Spark processing error**: Verify `docker ps` shows `lakehousex-spark-connect` as `healthy` on port `15002`, and check `docker logs lakehousex-spark-connect`.
- **MinIO connection error inside Spark**: Ensure `lakehousex-minio` and `lakehousex-spark-connect` share the `lakehousex_network` Docker bridge network and `SPARK_ICEBERG_S3_ENDPOINT=http://minio:9000`.
- **PostgreSQL `iceberg_catalog` unreachable from Docker Spark**: Confirm local PostgreSQL listens on port `5434` (`POSTGRES_PORT`) and Docker allows `host.docker.internal`.
