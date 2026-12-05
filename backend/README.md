# LakeHouseX Backend (Phase 1 & Phase 2)

FastAPI backend providing health/metadata endpoints, PostgreSQL metadata persistence (SQLAlchemy 2.x + Alembic), and a real file ingestion engine storing raw CSV, JSON, and NDJSON files in MinIO.

---

## 1. Architecture

```text
Client (multipart/form-data)
  │
  ▼  POST /api/v1/ingestion/upload
FastAPI Endpoint (app/api/v1/endpoints/ingestion.py)
  │
  ├──► file_validator.py   Stream chunks -> temp file + SHA-256 + size/ext checks
  ├──► schema_detector.py  Validate CSV/JSON/NDJSON & conservatively infer schema
  ├──► storage_service.py  Ensure MinIO bucket & upload untouched original object
  │       Key: workspaces/{workspace_id}/datasets/{dataset_id}/original/{filename}
  └──► PostgreSQL (SQLAlchemy 2.x)
          Persist Dataset + IngestionJob (+ compensating MinIO delete on DB failure)
```

---

## 2. Environment Variables

Copy [.env.example](.env.example) (or root [../.env.example](../.env.example)) to `.env`. Never commit `.env` files.

| Variable | Description | Default / Example |
| --- | --- | --- |
| `ENVIRONMENT` | `development`, `staging`, `production`, `test` | `development` |
| `API_V1_PREFIX` | Versioned API prefix | `/api/v1` |
| `DATABASE_URL` | PostgreSQL SQLAlchemy psycopg3 URL | `postgresql+psycopg://postgres:...@localhost:5434/lakehouse_db` |
| `MINIO_ENDPOINT` | MinIO host:port (`minio:9000` inside Compose) | `localhost:9000` |
| `MINIO_ACCESS_KEY` | MinIO access key (or `MINIO_ROOT_USER`) | `change_me_minio_user` |
| `MINIO_SECRET_KEY` | MinIO secret key (or `MINIO_ROOT_PASSWORD`) | `change_me_minio_password` |
| `MINIO_BUCKET_RAW` | Target bucket for original uploaded files | `lakehousex-raw` |
| `MINIO_SECURE` | Enable TLS for MinIO | `false` |
| `MAX_UPLOAD_SIZE_BYTES` | Max upload size per file | `52428800` (50 MB) |
| `PREVIEW_MAX_ROWS` | Max rows returned by `/preview` | `50` |

---

## 3. PostgreSQL, MinIO & Docker Compose Setup

### Docker Compose (MinIO + PostgreSQL)
Start both services:
```bash
docker compose up -d
```
If you already run a local PostgreSQL instance (e.g., on port `5434` or `5432`), start **only MinIO** via Docker Compose to avoid port conflicts:
```bash
docker compose up -d minio
```

### Run Migrations & Start API
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 4. API Endpoints (`/api/v1`)

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Application liveness status |
| `GET` | `/api/v1/health/database` | Live PostgreSQL connectivity check |
| `GET` | `/api/v1/info` | Application name, API version, environment |
| `POST` | `/api/v1/ingestion/upload` | Upload CSV/JSON/NDJSON, detect schema, store in MinIO, persist metadata |
| `GET` | `/api/v1/ingestion/jobs` | Paginated ingestion jobs (`page`, `page_size`, `status`, `workspace_id`) |
| `GET` | `/api/v1/ingestion/jobs/{job_id}` | Single ingestion job metadata |
| `GET` | `/api/v1/datasets` | Paginated datasets (`file_format`, `storage_layer`, `workspace_id`, `search`) |
| `GET` | `/api/v1/datasets/{dataset_id}` | Dataset metadata + detected schema profile |
| `GET` | `/api/v1/datasets/{dataset_id}/preview` | Bounded preview of actual stored rows streamed from MinIO |

### Upload Example
```bash
curl -X POST http://localhost:8000/api/v1/ingestion/upload \
  -F "file=@./orders.csv" \
  -F "dataset_name=orders_raw"
```

### Example `201 Created` Response (Abbreviated)
```json
{
  "message": "File ingested and stored successfully.",
  "dataset": {
    "id": "b1f2c3d4-...",
    "name": "orders_raw",
    "original_filename": "orders.csv",
    "file_format": "csv",
    "file_size_bytes": 1240,
    "storage_layer": "raw",
    "record_count": 25,
    "storage_bucket": "lakehousex-raw",
    "storage_object_key": "workspaces/.../datasets/.../original/orders.csv",
    "upload_status": "completed",
    "content_checksum": "e3b0c442...",
    "schema_metadata": {
      "column_count": 3,
      "duplicate_columns": [],
      "schema_consistent": true
    }
  },
  "ingestion_job": {
    "id": "a9e8d7c6-...",
    "status": "completed",
    "records_processed": 25
  }
}
```

---

## 5. Duplicate Policy & Schema Detection

- **Duplicate Handling**: SHA-256 checksum is computed incrementally while streaming the uploaded file. Within a workspace, a unique constraint `(workspace_id, content_checksum)` prevents duplicate dataset registrations. Duplicate uploads return `HTTP 409 Conflict` (`code: "duplicate_dataset"`) referencing the existing dataset without modifying or overwriting it. Concurrent races caught by PostgreSQL trigger compensating object deletion in MinIO.
- **Schema Detection**:
  - Supports **CSV** (UTF-8 / UTF-8 BOM, quoted fields, escaped quotes, duplicate column reporting, strict column-count check), **JSON** (array of objects or single object, nested `JSON/Object`, inconsistent-key detection), and **NDJSON** (line-by-line parsing with exact malformed line reporting).
  - Conservative type inference: `String`, `Integer`, `Decimal`, `Boolean`, `Date`, `DateTime`, `Email`, `Phone`, `Null`, `JSON/Object` (`Email` and `Phone` require at least 2 matching non-null values).

---

## 6. Running Tests

```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```

### Known Phase 2 Limitations
- Bronze/Silver/Gold processing, Apache Spark, Apache Airflow, and Apache Iceberg table writes are intentionally deferred to later phases.
- Authentication/RBAC is not yet implemented (`workspace_id` defaults to `"Default Workspace"` when omitted).
