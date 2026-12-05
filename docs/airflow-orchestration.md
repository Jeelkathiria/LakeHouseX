# LakeHouseX — Phase 6: Apache Airflow Orchestration

LakeHouseX integrates **Apache Airflow 2.10.5** (`LocalExecutor`) in Docker Compose with an isolated internal PostgreSQL metadata database (`airflow-postgres`) to orchestrate real end-to-end medallion pipelines.

---

## 1. Docker Services & Isolation

| Container | Image | Port | Purpose |
| --- | --- | --- | --- |
| `lakehousex-airflow-postgres` | `postgres:16-alpine` | internal `5432` | Dedicated Airflow metadata DB (isolated from `lakehouse_db` and `iceberg_catalog`) |
| `lakehousex-airflow-init` | `apache/airflow:2.10.5-python3.12` | — | Runs `airflow db migrate` & creates admin user from env vars |
| `lakehousex-airflow-webserver` | `apache/airflow:2.10.5-python3.12` | `8080:8080` | Airflow UI & v1 REST API (Basic Auth enabled) |
| `lakehousex-airflow-scheduler` | `apache/airflow:2.10.5-python3.12` | internal | Executes DAG tasks (`./airflow/dags:/opt/airflow/dags`) |

---

## 2. Medallion DAG Workflow (`lakehousex_medallion_pipeline`)

Implemented in [lakehousex_medallion_dag.py](../airflow/dags/lakehousex_medallion_dag.py):

```text
validate_bronze -> verify_bronze_metadata -> transform_silver -> verify_silver
  -> store_rejected_metrics -> build_gold -> verify_gold -> persist_final_status
```

- Every task calls the live LakeHouseX FastAPI backend (`LAKEHOUSEX_BACKEND_URL`, defaulting to `http://host.docker.internal:8000`) and exchanges verified IDs/metrics via Airflow XCom.
- `persist_final_status` runs with `TriggerRule.ALL_DONE` so both successes and upstream failures synchronize accurate task states, `failed_task`, table IDs, and `records_processed` into LakeHouseX PostgreSQL (`pipeline_runs`).
- **No Premature Completion:** Triggering returns `queued`/`running`; terminal `completed`/`failed` state is reached only after Airflow task execution finishes.
- **Duplicate Protection:** Concurrent triggers return `HTTP 409 Conflict`, and identical completed triggers return the existing run (`idempotent_hit: true`) unless `force_rerun: true`.

---

## 3. Orchestration Endpoints (`/api/v1/orchestration`)

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/orchestration/health` | Check Airflow webserver, metadatabase & scheduler health |
| `POST` | `/api/v1/orchestration/pipelines` | Register a reusable pipeline definition |
| `GET` | `/api/v1/orchestration/pipelines` | List pipeline definitions |
| `POST` | `/api/v1/orchestration/trigger` | Trigger Airflow DAG run (`lakehousex_medallion_pipeline`) |
| `GET` | `/api/v1/orchestration/runs` | List orchestrated `pipeline_runs` |
| `GET` | `/api/v1/orchestration/runs/{run_id}` | Synchronize & return live run + task states |
| `GET` | `/api/v1/orchestration/runs/{run_id}/tasks` | Retrieve task-level Airflow instance states |
| `GET` | `/api/v1/orchestration/runs/{run_id}/logs` | Fetch live Airflow task logs (`task_id`, `try_number`) |
| `POST` | `/api/v1/orchestration/runs/{run_id}/sync` | Callback endpoint used by DAG finalization task |

---

## 4. Starting & Troubleshooting (Windows PowerShell)

```powershell
# Start full infrastructure (MinIO + Spark Connect + Airflow)
docker compose up -d minio spark-connect airflow-webserver airflow-scheduler

# Check health & inspect Airflow logs if needed
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
docker logs --tail 50 lakehousex-airflow-scheduler
```
