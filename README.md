# LakeHouseX

LakeHouseX is an end-to-end **Data Lakehouse Platform** engineered with modular FastAPI services, PostgreSQL metadata tracking, MinIO S3-compatible object storage, Apache Spark 4.0, and Apache Iceberg v2 Bronze tables.

## Current Implementation Status

| Phase | Component | Status | Notes |
| --- | --- | --- | --- |
| Phase 1 | Backend Foundation & PostgreSQL | Implemented | FastAPI, SQLAlchemy 2.x, Alembic migrations, structured logging, health & info endpoints |
| Phase 2 | Raw File Ingestion Engine | Implemented | Streaming CSV/JSON/NDJSON uploads, SHA-256 checksums, schema inference, MinIO `lakehousex-raw` |
| Phase 3 | Bronze Data Lakehouse | Implemented | PySpark (`SparkConnect` 4.0) + Apache Iceberg v2 (`JdbcCatalog` + `S3FileIO`), MinIO `lakehousex-lakehouse`, snapshots & previews |
| Phase 4+ | Silver / Gold / Airflow / dbt | Planned | Scheduled for upcoming phases |

## Technology Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, shadcn/ui, Recharts
- **Backend:** Python 3.12+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x, Alembic, psycopg3
- **Lakehouse Compute & Table Format:** Apache Spark 4.0 (`pyspark[connect]==4.0.5`), Apache Iceberg 1.12.0 (`S3FileIO` + PostgreSQL `JdbcCatalog`)
- **Storage & Metadata:** MinIO (`pgsty/minio:latest`) and PostgreSQL 16
- **Testing:** Pytest + HTTPX (unit, failure-mode, and live Spark/Iceberg/MinIO integration suites)

## Quick Start (Windows PowerShell)

1. **Create local environment configuration:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Fill in PostgreSQL (`5434`) and MinIO credentials in `.env` before starting services.

2. **Start MinIO & Apache Spark Connect containers:**
   ```powershell
   docker compose up -d minio spark-connect
   ```

3. **Apply Alembic migrations & start the FastAPI backend:**
   ```powershell
   cd backend
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
   ```
   API docs: `http://localhost:8000/docs` | Health: `http://localhost:8000/api/v1/health/database`

4. **Start the frontend dev server (optional):**
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Bronze Data Lakehouse Guide](docs/bronze-layer.md)
- [Backend Service & API Guide](backend/README.md)
