# LakeHouseX Architecture

This document outlines the **current Phase 1 foundation** and the **planned target architecture** for LakeHouseX.

---

## 1. Phase 1 Foundation (Implemented)

Phase 1 establishes the core platform skeleton without business logic, pipelines, or application UI:

```text
+-------------------+        HTTP / JSON         +------------------------+
|  Frontend Shell   | -------------------------> |   FastAPI Backend      |
|  React + Vite     |   CORS (env-configured)    |   GET /api/health      |
|  Tailwind + Router|                            |   Pydantic Settings    |
+-------------------+                            +------------------------+
                                                             |
                                             Prepared Config | (Phase 2+)
                                                             v
+-------------------------------------------------------------------------+
|                     Docker Compose Infrastructure                        |
|   +-------------------------------+   +-----------------------------+   |
|   | PostgreSQL 16                 |   | MinIO Object Storage        |   |
|   | Port: 5432                    |   | API: 9000 / Console: 9001   |   |
|   | Volume: postgres_data         |   | Volume: minio_data          |   |
|   +-------------------------------+   +-----------------------------+   |
+-------------------------------------------------------------------------+
```

### Implemented Modules
- **`frontend/`**: Vite + React + TypeScript application configured with Tailwind CSS v4, `@/*` path aliases, React Router shell, ESLint, `shadcn/ui` preparation (`components.json`, `src/utils/cn.ts`, theme CSS variables), and `recharts` dependency preparation.
- **`backend/`**: Modular FastAPI layout (`api/`, `core/`, `models/`, `schemas/`, `services/`, `repositories/`), environment-driven `Settings` via `pydantic-settings`, lazy SQLAlchemy `Base` / `Engine` / `get_db` preparation, and `GET /api/health`.
- **`docker-compose.yml`**: Container definitions for PostgreSQL and MinIO with persistent named volumes, health checks, and isolated bridge networking.

---

## 2. Planned Platform Architecture (Future Phases)

The following components are **not yet implemented** and will be introduced incrementally in subsequent phases:

1. **Medallion Lakehouse Storage (MinIO + Apache Iceberg)**
   - **Bronze / Raw Zone**: Immutable landing zone for ingested source datasets (`data/raw/`, `lakehousex-raw` bucket).
   - **Silver / Processed Zone**: Cleaned, schema-enforced, deduplicated Iceberg tables.
   - **Gold / Curated Zone**: Analytics-ready dimensional and aggregated tables (`lakehousex-processed` bucket).

2. **Compute & Transformation Layer**
   - **Apache Spark / PySpark**: Distributed ingestion, schema validation, and Bronze-to-Silver processing jobs.
   - **dbt**: Modular SQL models, incremental transformations, lineage documentation, and data quality tests for Gold layer modeling.

3. **Orchestration & Metadata**
   - **Apache Airflow**: DAG-based pipeline scheduling, retries, SLA monitoring, and backfill orchestration.
   - **PostgreSQL**: Operational metadata store for pipeline run state, dataset catalog metadata, and Airflow/Iceberg catalog backing.

4. **Observability & Control Plane UI**
   - **FastAPI Control Plane**: REST endpoints for pipeline metadata, storage metrics, dataset lineage, and job triggers.
   - **React Dashboard**: Interactive Lakehouse overview, pipeline run timelines, storage telemetry (via Recharts), and catalog explorer (via shadcn/ui).
