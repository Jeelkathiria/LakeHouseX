# LakeHouseX Backend (Phases 1 – 3)

FastAPI backend providing health/metadata endpoints, PostgreSQL metadata persistence (SQLAlchemy 2.x + Alembic), streaming raw file ingestion to MinIO (`lakehousex-raw`), and Apache Spark + Apache Iceberg Bronze table processing (`lakehousex-lakehouse`).

---

## 1. Architecture

```text
Client (multipart/form-data)
  │
  ├──► POST /api/v1/ingestion/upload (Phase 2)
  │      ├── file_validator.py   Stream chunks -> temp file + SHA-256 + size/ext checks
  │      ├── schema_detector.py  Validate CSV/JSON/NDJSON & conservatively infer schema
  │      └── storage_service.py  Store untouched original in MinIO `lakehousex-raw`
  │
  └──► POST /api/v1/bronze/process/{dataset_id} (Phase 3)
         ├── bronze_orchestrator.py  PENDING -> RUNNING -> COMPLETED/FAILED + idempotency
         ├── bronze_service.py       Stream raw from MinIO -> staging -> Spark read
         ├── bronze_reader.py        Preserve source columns/nulls + attach `_lhx_*` metadata
         └── bronze_writer.py        Write Iceberg v2 (`JdbcCatalog` + `S3FileIO`) in `lakehousex-lakehouse`
```

---

## 2. Key Environment Variables

Copy [.env.example](.env.example) (or root [../.env.example](../.env.example)) to `.env`. Never commit `.env` files.

| Variable | Description | Default / Example |
| --- | --- | --- |
| `ENVIRONMENT` | `development`, `staging`, `production`, `test` | `development` |
| `API_V1_PREFIX` | Versioned API prefix | `/api/v1` |
| `DATABASE_URL` | PostgreSQL SQLAlchemy psycopg3 URL | `postgresql+psycopg://postgres:...@localhost:5434/lakehouse_db` |
| `MINIO_ENDPOINT` | MinIO host:port (`minio:9000` inside Compose) | `localhost:9000` |
| `MINIO_ACCESS_KEY` | MinIO access key (or `MINIO_ROOT_USER`) | `change_me_minio_user` |
| `MINIO_SECRET_KEY` | MinIO secret key (or `MINIO_ROOT_PASSWORD`) | `change_me_minio_password` |
| `MINIO_BUCKET_RAW` | Bucket for untouched raw files | `lakehousex-raw` |
| `MINIO_BUCKET_LAKEHOUSE` | Bucket for Apache Iceberg warehouse | `lakehousex-lakehouse` |
| `SPARK_CONNECT_URL` | Spark Connect gRPC endpoint (blank for `local[*]`) | `sc://localhost:15002` |
| `ICEBERG_CATALOG_NAME` | Spark SQL catalog identifier | `lhx_bronze` |
| `ICEBERG_CATALOG_TYPE` | Iceberg catalog backend (`jdbc`) | `jdbc` |
| `ICEBERG_JDBC_SCHEMA` | Isolated PostgreSQL schema for Iceberg catalog | `iceberg_catalog` |
| `BRONZE_PREVIEW_MAX_ROWS` | Max rows returned by Bronze table preview | `100` |

---

## 3. Infrastructure, Migrations & Running API

Start MinIO & Spark Connect (`lakehousex-spark-connect` runs Spark 4.0 + Java 17 + Iceberg 1.12.0 `S3FileIO`):

```powershell
docker compose up -d minio spark-connect
```

Run Alembic migrations and start Uvicorn:

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 4. API Endpoints (`/api/v1`)

### Health & Info (Phase 1)
- `GET /api/v1/health` — Application liveness status
- `GET /api/v1/health/database` — Live PostgreSQL connectivity check
- `GET /api/v1/info` — Application metadata and environment

### Raw Ingestion & Datasets (Phase 2)
- `POST /api/v1/ingestion/upload` — Upload CSV/JSON/NDJSON, detect schema, store in `lakehousex-raw`
- `GET /api/v1/ingestion/jobs` / `GET /api/v1/ingestion/jobs/{job_id}` — Ingestion job history
- `GET /api/v1/datasets` / `GET /api/v1/datasets/{dataset_id}` — Dataset catalog and schema profile
- `GET /api/v1/datasets/{dataset_id}/preview` — Bounded raw record preview from MinIO

### Bronze Data Lakehouse (Phase 3)
- `POST /api/v1/bronze/process/{dataset_id}` — Trigger or return idempotent Iceberg Bronze processing (`{"ingestion_job_id": "...", "reprocess": false}`)
- `GET /api/v1/bronze/tables` — List registered Iceberg Bronze tables (`workspace_id`, `search`, pagination)
- `GET /api/v1/bronze/tables/{table_id}` — Bronze table metadata and Spark/Iceberg schema
- `GET /api/v1/bronze/tables/{table_id}/preview` — Bounded preview (`limit`, `offset`) read directly from Apache Iceberg
- `GET /api/v1/bronze/processing` — Processing run history (`workspace_id`, `dataset_id`, `status`)
- `GET /api/v1/bronze/processing/{processing_id}` — Single processing run status and snapshot details

---

## 5. Running Tests

```powershell
.\backend\.venv\Scripts\pytest.exe backend/tests -v
```

See [../docs/bronze-layer.md](../docs/bronze-layer.md) for deep technical details on Spark Connect, Iceberg `S3FileIO`, `_lhx_*` metadata columns, and troubleshooting.
