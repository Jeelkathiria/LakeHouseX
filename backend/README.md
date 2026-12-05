# LakeHouseX Backend (Phases 1 – 6)

FastAPI backend providing health/metadata endpoints, PostgreSQL metadata persistence (SQLAlchemy 2.x + Alembic), streaming raw file ingestion (`lakehousex-raw`), Apache Spark + Iceberg Bronze/Silver/Rejected/Gold lakehouse processing (`lakehousex-lakehouse`), PySpark Transformation Engine, and Apache Airflow orchestration.

---

## 1. End-to-End Medallion Workflow

```text
Client / Apache Airflow (`lakehousex_medallion_pipeline`)
  │
  ├──► POST /api/v1/ingestion/upload                (Phase 2: CSV/JSON/NDJSON -> MinIO raw)
  ├──► POST /api/v1/bronze/process/{dataset_id}     (Phase 3: Spark -> Iceberg v2 Bronze)
  ├──► POST /api/v1/transformations/execute/{id}    (Phase 4: Rules, Cleaning, Metrics, Quarantine)
  ├──► POST /api/v1/silver/process/{dataset_id}     (Phase 5: Valid -> Silver Iceberg, Invalid -> Rejected Iceberg)
  ├──► POST /api/v1/gold/transformations/{id}/execute (Phase 5: Safe Analytics -> Gold Iceberg)
  └──► POST /api/v1/orchestration/trigger           (Phase 6: Trigger Airflow DAG & track PipelineRuns)
```

---

## 2. Environment Variables

Copy [.env.example](.env.example) (or root [../.env.example](../.env.example)) to `.env`. Never commit `.env` files.

| Variable | Description | Default / Example |
| --- | --- | --- |
| `DATABASE_URL` | PostgreSQL SQLAlchemy psycopg3 URL | `postgresql+psycopg://postgres:...@localhost:5434/lakehouse_db` |
| `MINIO_ENDPOINT` | MinIO host:port (`minio:9000` inside Compose) | `localhost:9000` |
| `MINIO_BUCKET_RAW` | Bucket for untouched raw files | `lakehousex-raw` |
| `MINIO_BUCKET_LAKEHOUSE` | Bucket for Iceberg Bronze/Silver/Rejected/Gold | `lakehousex-lakehouse` |
| `SPARK_CONNECT_URL` | Spark Connect gRPC endpoint (blank for `local[*]`) | `sc://localhost:15002` |
| `ICEBERG_CATALOG_NAME` | Spark SQL Iceberg catalog identifier | `lhx_bronze` |
| `ICEBERG_CATALOG_TYPE` | Iceberg catalog backend (`jdbc`) | `jdbc` |
| `ICEBERG_JDBC_SCHEMA` | Isolated PostgreSQL schema for Iceberg catalog | `iceberg_catalog` |
| `AIRFLOW_BASE_URL` | Apache Airflow REST API base URL | `http://localhost:8080` |
| `AIRFLOW_DAG_ID` | Primary medallion Airflow DAG ID | `lakehousex_medallion_pipeline` |

---

## 3. Infrastructure, Migrations & Running API

```powershell
# 1. Start MinIO, Spark Connect & Airflow
docker compose up -d minio spark-connect airflow-webserver airflow-scheduler

# 2. Apply migrations & start Uvicorn
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 4. API Endpoints Summary (`/api/v1`)

- **Health & Info (Phase 1):** `/api/v1/health`, `/api/v1/health/database`, `/api/v1/info`
- **Ingestion & Datasets (Phase 2):** `/api/v1/ingestion/upload`, `/api/v1/ingestion/jobs`, `/api/v1/datasets`, `/api/v1/datasets/{id}/preview`
- **Bronze Lakehouse (Phase 3):** `/api/v1/bronze/process/{dataset_id}`, `/api/v1/bronze/tables`, `/api/v1/bronze/tables/{id}/preview`, `/api/v1/bronze/processing`
- **PySpark Transformation Engine (Phase 4):** `/api/v1/transformations/rules`, `/api/v1/transformations/execute/{dataset_id}`, `/api/v1/transformations/{run_id}`, `/api/v1/transformations/{run_id}/metrics`, `/api/v1/transformations/{run_id}/rejected-records`, `/api/v1/transformations/{run_id}/preview`, `/api/v1/transformations/{run_id}/retry`
- **Silver & Rejected Quarantine (Phase 5):** `/api/v1/silver/process/{dataset_id}`, `/api/v1/silver/tables`, `/api/v1/silver/tables/{id}/preview`, `/api/v1/silver/rejected-records`
- **Gold Lakehouse (Phase 5):** `/api/v1/gold/transformations`, `/api/v1/gold/transformations/{id}/execute`, `/api/v1/gold/tables`, `/api/v1/gold/tables/{id}/preview`
- **Airflow Orchestration (Phase 6):** `/api/v1/orchestration/health`, `/api/v1/orchestration/pipelines`, `/api/v1/orchestration/trigger`, `/api/v1/orchestration/runs`, `/api/v1/orchestration/runs/{id}/tasks`, `/api/v1/orchestration/runs/{id}/logs`

---

## 5. Running Tests

```powershell
.\backend\.venv\Scripts\pytest.exe backend/tests -v
```
