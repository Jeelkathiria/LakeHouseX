# LakeHouseX Architecture

This document outlines the implemented platform architecture through **Phase 3 (Bronze Data Lakehouse)** and upcoming medallion phases.

---

## 1. Current Architecture (Phases 1 – 3 Implemented)

```text
+-------------------+        HTTP / JSON         +-----------------------------------+
|  Frontend Shell   | -------------------------> |         FastAPI Backend           |
|  React + Vite     |   CORS (env-configured)    | /api/v1/{health,info,ingestion,   |
|  Tailwind + Router|                            |          datasets,bronze}         |
+-------------------+                            +-----------------------------------+
                                                   │           │               │
                                  SQLAlchemy 2.x   │           │ MinIO SDK     │ Spark Connect
                                  + Alembic        │           │               │ (sc://localhost:15002)
                                                   ▼           ▼               ▼
+---------------------------------------------------------------------------------------------------+
|                              Infrastructure (PostgreSQL + Docker Compose)                          |
|   +-------------------------------+   +-----------------------------+   +-----------------------+ |
|   | PostgreSQL 16                 |   | MinIO Object Storage        |   | Spark Connect 4.0     | |
|   | - public.* metadata & runs    |   | - lakehousex-raw (Phase 2)  |   | - Java 17 + PySpark   | |
|   | - iceberg_catalog.* pointers  |   | - lakehousex-lakehouse      |   | - Iceberg 1.12 S3FileIO| |
|   +-------------------------------+   +-----------------------------+   +-----------------------+ |
+---------------------------------------------------------------------------------------------------+
```

### Implemented Modules
- **Phase 1 — Foundation (`backend/app/core/`, `db/`, `models/`, `alembic/`):** Environment-driven `Settings`, structured logging, exception hierarchy, SQLAlchemy 2.x session pooling, and versioned Alembic migrations.
- **Phase 2 — Raw Ingestion (`file_validator.py`, `schema_detector.py`, `ingestion_service.py`):** Streaming chunk validation, SHA-256 duplicate protection per workspace, conservative schema inference, and untouched raw storage in `lakehousex-raw`.
- **Phase 3 — Bronze Lakehouse (`backend/app/bronze/`, `bronze_orchestrator.py`, `endpoints/bronze.py`):** Reads raw CSV/JSON/NDJSON via PySpark (`apache/spark:4.0.0` Spark Connect container), preserves duplicates/nulls, attaches `_lhx_*` metadata columns, writes Apache Iceberg v2 tables to `lakehousex-lakehouse` via `S3FileIO` (`JdbcCatalog` in PostgreSQL `iceberg_catalog`), tracks `BronzeTable` + `BronzeProcessing` state, and serves bounded Iceberg previews.

---

## 2. Planned Roadmap (Phase 4+)

1. **Silver & Gold Medallion Zones:** Cleaned/deduplicated Silver Iceberg tables and analytics-ready Gold curated models (`dbt` SQL models and quality tests).
2. **Orchestration:** Apache Airflow DAG scheduling, backfills, and SLA monitoring.
3. **Interactive Control Plane UI:** Connecting the React frontend dashboards to the live `/api/v1` endpoints.
