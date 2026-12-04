# Docker Infrastructure Notes

This directory is reserved for service-specific Dockerfiles, initialization scripts, and container configurations added in later phases (e.g., backend/frontend production Dockerfiles, Apache Spark, and Apache Airflow).

In Phase 1, core stateful infrastructure services (`postgres` and `minio`) are defined in the root [docker-compose.yml](../../docker-compose.yml).
