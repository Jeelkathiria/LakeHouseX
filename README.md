# LakeHouseX

LakeHouseX is an end-to-end **Data Lakehouse Platform** engineered with modular FastAPI services, PostgreSQL metadata tracking, MinIO S3-compatible object storage, Apache Spark 4.0, Apache Iceberg v2 (`S3FileIO`), and Apache Airflow 2.10.5 orchestration.

## Current Implementation Status (Phases 1 – 6 Complete)

| Phase | Component | Status | Notes |
| --- | --- | --- | --- |
| Phase 1 | Backend Foundation & PostgreSQL | Implemented | FastAPI, SQLAlchemy 2.x, Alembic migrations, structured logging, health & info endpoints |
| Phase 2 | Raw File Ingestion Engine | Implemented | Streaming CSV/JSON/NDJSON uploads, SHA-256 checksums, schema inference, MinIO `lakehousex-raw` |
| Phase 3 | Bronze Data Lakehouse | Implemented | PySpark (`SparkConnect` 4.0) + Apache Iceberg v2 (`JdbcCatalog` + `S3FileIO`), MinIO `lakehousex-lakehouse` |
| Phase 4 | PySpark Transformation Engine | Implemented | Safe schema enforcement (`try_cast`), cleaning, configurable rules, rejected quarantine, reconciled metrics |
| Phase 5 | Silver & Gold Lakehouse | Implemented | Iceberg v2 Silver & Rejected tables + configurable SQL-safe Gold analytical aggregations |
| Phase 6 | Apache Airflow Orchestration | Implemented | Airflow 2.10.5 (`LocalExecutor`, isolated Postgres), live medallion DAG, task status & log APIs |
| Phase 9 | Full Frontend Integration | Planned | Preserved React/TypeScript/Vite UI shell ready for backend wiring |

## Technology Stack

- **Frontend:** React, TypeScript, Vite, Tailwind CSS, shadcn/ui, Recharts
- **Backend:** Python 3.12+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.x, Alembic, psycopg3
- **Lakehouse Compute & Table Format:** Apache Spark 4.0 (`pyspark[connect]==4.0.5`), Apache Iceberg 1.12.0 (`S3FileIO` + PostgreSQL `JdbcCatalog`)
- **Orchestration:** Apache Airflow 2.10.5 (`LocalExecutor` + isolated PostgreSQL DB)
- **Storage & Metadata:** MinIO (`pgsty/minio:latest`) and PostgreSQL 16
- **Testing:** Pytest + HTTPX (unit, failure-mode, live Spark/Iceberg/MinIO/Airflow integration & E2E suites)

## Quick Start (Windows PowerShell)

1. **Create local environment configuration:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Fill in PostgreSQL (`5434`), MinIO, and Airflow credentials/keys in `.env`.

2. **Start MinIO, Apache Spark Connect & Apache Airflow:**
   ```powershell
   docker compose up -d minio spark-connect airflow-webserver airflow-scheduler
   ```

3. **Apply Alembic migrations & start the FastAPI backend:**
   ```powershell
   cd backend
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
   ```
   - API Swagger Docs: `http://localhost:8000/docs`
   - Airflow Web UI: `http://localhost:8080`
   - MinIO Console: `http://localhost:9001`

4. **Run the Full Test Suite:**
   ```powershell
   .\backend\.venv\Scripts\pytest.exe backend/tests -v
   ```

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Bronze Data Lakehouse Guide](docs/bronze-layer.md)
- [PySpark Transformation Engine Guide](docs/transformation-engine.md)
- [Silver Lakehouse & Rejected Records Guide](docs/silver-layer.md)
- [Gold Analytical Lakehouse Guide](docs/gold-layer.md)
- [Apache Airflow Orchestration Guide](docs/airflow-orchestration.md)
- [Backend Service & API Guide](backend/README.md)
