# LakeHouseX Architecture (Phases 1 – 6)

This document describes the complete **LakeHouseX Data Engineering Platform** across raw ingestion, Medallion Apache Iceberg lakehouse storage, PySpark transformation & data quality quarantine, and Apache Airflow orchestration.

---

## 1. Platform Architecture

```text
+-------------------+      HTTP / JSON       +---------------------------------------------+
|  Frontend UI      | ---------------------> |             FastAPI Backend                 |
|  React + Vite     |   CORS (env-driven)    | /api/v1/{ingestion,datasets,bronze,         |
|  (Phase 9 wiring) |                        |  transformations,silver,gold,orchestration} |
+-------------------+                        +---------------------------------------------+
                                               │             │              │           │
                       SQLAlchemy 2.x          │   MinIO SDK │ Spark Connect│  REST v1  │
                       + Alembic               │             │ gRPC :15002  │  :8080    │
                                               ▼             ▼              ▼           ▼
+---------------------------------------------------------------------------------------------------+
|                                   LakeHouseX Infrastructure                                        |
|  +-----------------------+  +---------------------------+  +--------------------+  +------------+  |
|  | PostgreSQL 16 (:5434) |  | MinIO (:9000 / :9001)     |  | Spark Connect 4.0  |  | Airflow    |  |
|  | - public.* metadata   |  | - lakehousex-raw          |  | - Java 17 Runtime  |  | 2.10.5     |  |
|  | - iceberg_catalog.*   |  | - lakehousex-lakehouse:   |  | - Iceberg 1.12.0   |  | LocalExec  |  |
|  |   (Iceberg JdbcCatalog)|  |   * bronze_ws_*          |  | - S3FileIO         |  | + isolated |  |
|  +-----------------------+  |   * silver_ws_*           |  +--------------------+  | airflow_db |  |
|                             |   * rejected_ws_*         |                          +------------+  |
|                             |   * gold_ws_*             |                                          |
|                             +---------------------------+                                          |
+---------------------------------------------------------------------------------------------------+
```

---

## 2. Implemented Medallion Data Flow

1. **Raw Ingestion (Phase 2):** Streams uploaded CSV/JSON/NDJSON payloads into `lakehousex-raw` without altering source bytes, computing SHA-256 deduplication and conservative schema profiles.
2. **Bronze Layer (Phase 3):** Spark Connect reads raw objects, attaches `_lhx_*` lineage columns (preserving nulls and duplicates), and writes snapshot-versioned Iceberg v2 tables under `bronze_ws_*`.
3. **Transformation Engine (Phase 4):** Reads Bronze tables safely, runs configurable ordered rules & ANSI-safe `try_cast` schema enforcement, preserves original payloads in rejected records, and computes reconciled Spark metrics (`input = processed + rejected + duplicates_removed`).
4. **Silver & Rejected Layers (Phase 5):** Writes valid transformed rows into `silver_ws_*` Iceberg v2 tables and isolates invalid rows into separate `rejected_ws_*` Iceberg tables + PostgreSQL `rejected_record_metadata`.
5. **Gold Layer (Phase 5):** Executes configurable SQL-safe multi-table joins, date bucketing, conditional aggregations, derived metrics, and top-N sorting into `gold_ws_*` Iceberg v2 analytical tables.
6. **Airflow Orchestration (Phase 6):** `lakehousex_medallion_pipeline` DAG runs end-to-end validation, transformations, Gold builds, and status synchronization against live FastAPI endpoints.
