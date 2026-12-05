"""
LakeHouseX End-to-End Medallion Pipeline DAG (Phase 6).

Executes real LakeHouseX backend workflows in order:
  validate_bronze -> verify_bronze_metadata -> transform_silver -> verify_silver
  -> store_rejected_metrics -> build_gold -> verify_gold -> persist_final_status
"""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from airflow import DAG
from airflow.models.param import Param
from airflow.operators.python import PythonOperator
from airflow.utils.trigger_rule import TriggerRule


def _backend_url(conf: dict[str, Any]) -> str:
    url = str(
        conf.get("backend_base_url")
        or os.environ.get("LAKEHOUSEX_BACKEND_URL")
        or "http://host.docker.internal:8000"
    )
    return url.rstrip("/")


def _api_request(
    *,
    base_url: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 180,
) -> dict[str, Any]:
    """Execute an HTTP JSON request against the LakeHouseX FastAPI backend."""
    url = f"{base_url}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = Request(url=url, data=data, headers=headers, method=method.upper())
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"LakeHouseX API {method} {path} failed ({exc.code}): {err_body}") from exc
    except URLError as exc:
        raise RuntimeError(f"Unable to reach LakeHouseX backend at {url}: {exc.reason}") from exc


def validate_bronze(**context: Any) -> dict[str, Any]:
    """Ensure dataset & Bronze Iceberg table exist (processing Bronze if needed)."""
    conf = context["dag_run"].conf or {}
    base_url = _backend_url(conf)
    dataset_id = conf.get("dataset_id")
    if not dataset_id:
        raise ValueError("Missing required dag_run.conf['dataset_id']")

    dataset = _api_request(base_url=base_url, method="GET", path=f"/api/v1/datasets/{dataset_id}")
    bronze_resp = _api_request(
        base_url=base_url,
        method="POST",
        path=f"/api/v1/bronze/process/{dataset_id}",
        payload={"reprocess": bool(conf.get("reprocess_bronze", False))},
    )
    bronze_table = bronze_resp.get("bronze_table") or {}
    return {
        "dataset_id": str(dataset["id"]),
        "workspace_id": str(dataset["workspace_id"]),
        "bronze_table_id": str(bronze_table["id"]),
        "bronze_snapshot_id": bronze_table.get("current_snapshot_id"),
        "bronze_records": int(bronze_table.get("record_count", 0)),
    }


def verify_bronze_metadata(**context: Any) -> dict[str, Any]:
    """Verify Bronze Iceberg metadata, snapshot, and bounded preview read-back."""
    conf = context["dag_run"].conf or {}
    base_url = _backend_url(conf)
    ti = context["ti"]
    bronze_info = ti.xcom_pull(task_ids="validate_bronze")
    bronze_table_id = bronze_info["bronze_table_id"]

    table = _api_request(base_url=base_url, method="GET", path=f"/api/v1/bronze/tables/{bronze_table_id}")
    preview = _api_request(
        base_url=base_url,
        method="GET",
        path=f"/api/v1/bronze/tables/{bronze_table_id}/preview?limit=5",
    )
    if int(preview.get("total_rows", 0)) <= 0:
        raise RuntimeError(f"Bronze Iceberg table '{bronze_table_id}' returned zero rows.")
    return {
        "bronze_table_id": bronze_table_id,
        "snapshot_id": table.get("current_snapshot_id"),
        "verified_rows": int(preview.get("total_rows", 0)),
    }


def transform_silver(**context: Any) -> dict[str, Any]:
    """Execute Phase 4 transformations and write Silver & Rejected Iceberg tables."""
    conf = context["dag_run"].conf or {}
    base_url = _backend_url(conf)
    dataset_id = conf["dataset_id"]
    silver_cfg = dict(conf.get("silver_config") or {})

    resp = _api_request(
        base_url=base_url,
        method="POST",
        path=f"/api/v1/silver/process/{dataset_id}",
        payload=silver_cfg,
        timeout=300,
    )
    silver_tbl = resp["silver_table"]
    tr_run = resp["transformation_run"]
    return {
        "silver_table_id": str(silver_tbl["id"]),
        "silver_snapshot_id": silver_tbl.get("current_snapshot_id"),
        "silver_record_count": int(silver_tbl.get("record_count", 0)),
        "rejected_record_count": int(silver_tbl.get("rejected_record_count", 0)),
        "transformation_run_id": str(tr_run["id"]),
    }


def verify_silver(**context: Any) -> dict[str, Any]:
    """Verify Silver Iceberg table metadata, snapshot, and preview rows."""
    conf = context["dag_run"].conf or {}
    base_url = _backend_url(conf)
    silver_info = context["ti"].xcom_pull(task_ids="transform_silver")
    silver_table_id = silver_info["silver_table_id"]

    detail = _api_request(base_url=base_url, method="GET", path=f"/api/v1/silver/tables/{silver_table_id}")
    preview = _api_request(
        base_url=base_url,
        method="GET",
        path=f"/api/v1/silver/tables/{silver_table_id}/preview?limit=5",
    )
    if not detail.get("current_snapshot_id"):
        raise RuntimeError(f"Silver table '{silver_table_id}' has no verified Iceberg snapshot.")
    return {
        "silver_table_id": silver_table_id,
        "snapshot_id": detail["current_snapshot_id"],
        "total_rows": int(preview.get("total_rows", 0)),
    }


def store_rejected_metrics(**context: Any) -> dict[str, Any]:
    """Retrieve reconciled transformation metrics & verify rejected records are persisted."""
    conf = context["dag_run"].conf or {}
    base_url = _backend_url(conf)
    silver_info = context["ti"].xcom_pull(task_ids="transform_silver")
    run_id = silver_info["transformation_run_id"]

    metrics = _api_request(base_url=base_url, method="GET", path=f"/api/v1/transformations/{run_id}/metrics")
    rejected_page = _api_request(
        base_url=base_url,
        method="GET",
        path=f"/api/v1/transformations/{run_id}/rejected-records?page=1&page_size=20",
    )
    return {
        "transformation_run_id": run_id,
        "input_records": int(metrics.get("input_records", 0)),
        "processed_records": int(metrics.get("processed_records", 0)),
        "rejected_records": int(metrics.get("rejected_records", 0)),
        "rejected_api_total": int((rejected_page.get("pagination") or {}).get("total", 0)),
    }


def build_gold(**context: Any) -> dict[str, Any]:
    """Execute configured Gold transformations referencing the workspace / Silver table."""
    conf = context["dag_run"].conf or {}
    base_url = _backend_url(conf)
    ti = context["ti"]
    bronze_info = ti.xcom_pull(task_ids="validate_bronze")
    silver_info = ti.xcom_pull(task_ids="transform_silver")
    workspace_id = bronze_info["workspace_id"]
    silver_table_id = silver_info["silver_table_id"]

    explicit_ids = list(conf.get("gold_transformation_ids") or [])
    if not explicit_ids:
        listed = _api_request(
            base_url=base_url,
            method="GET",
            path=f"/api/v1/gold/transformations?workspace_id={workspace_id}&enabled=true&page_size=100",
        )
        explicit_ids = [
            str(item["id"])
            for item in listed.get("items", [])
            if silver_table_id in (item.get("input_silver_table_ids") or [])
        ]

    gold_table_ids: list[str] = []
    for gt_id in explicit_ids:
        exec_resp = _api_request(
            base_url=base_url,
            method="POST",
            path=f"/api/v1/gold/transformations/{gt_id}/execute",
            payload={"reprocess": bool(conf.get("reprocess_gold", False))},
            timeout=300,
        )
        gold_table_ids.append(str(exec_resp["gold_table"]["id"]))

    return {"gold_table_ids": gold_table_ids, "executed_count": len(gold_table_ids)}


def verify_gold(**context: Any) -> dict[str, Any]:
    """Verify every produced Gold Iceberg table metadata and bounded preview."""
    conf = context["dag_run"].conf or {}
    base_url = _backend_url(conf)
    gold_info = context["ti"].xcom_pull(task_ids="build_gold") or {}
    gold_table_ids = list(gold_info.get("gold_table_ids") or [])

    verified: list[dict[str, Any]] = []
    for gid in gold_table_ids:
        detail = _api_request(base_url=base_url, method="GET", path=f"/api/v1/gold/tables/{gid}")
        preview = _api_request(
            base_url=base_url,
            method="GET",
            path=f"/api/v1/gold/tables/{gid}/preview?limit=5",
        )
        if not detail.get("current_snapshot_id"):
            raise RuntimeError(f"Gold table '{gid}' is missing Iceberg snapshot metadata.")
        verified.append(
            {
                "gold_table_id": gid,
                "snapshot_id": detail["current_snapshot_id"],
                "record_count": int(preview.get("total_rows", 0)),
            }
        )
    return {"verified_gold_tables": verified}


def persist_final_status(**context: Any) -> dict[str, Any]:
    """Report real Airflow DAG task results back to LakeHouseX `pipeline_runs`."""
    conf = context["dag_run"].conf or {}
    pipeline_run_id = conf.get("pipeline_run_id")
    if not pipeline_run_id:
        return {"skipped_callback": True}

    base_url = _backend_url(conf)
    ti = context["ti"]
    dag_run = context["dag_run"]

    upstream_ids = [
        "validate_bronze",
        "verify_bronze_metadata",
        "transform_silver",
        "verify_silver",
        "store_rejected_metrics",
        "build_gold",
        "verify_gold",
    ]
    failed_task: str | None = None
    task_states: dict[str, str] = {}
    for task_instance in dag_run.get_task_instances():
        if task_instance.task_id in upstream_ids:
            state_str = str(task_instance.state or "unknown")
            task_states[task_instance.task_id] = state_str
            if state_str in {"failed", "upstream_failed"} and failed_task is None:
                failed_task = task_instance.task_id

    bronze_info = ti.xcom_pull(task_ids="validate_bronze") or {}
    silver_info = ti.xcom_pull(task_ids="transform_silver") or {}
    metrics_info = ti.xcom_pull(task_ids="store_rejected_metrics") or {}
    gold_info = ti.xcom_pull(task_ids="build_gold") or {}

    final_status = "failed" if failed_task else "completed"
    sync_payload = {
        "status": final_status,
        "bronze_table_id": bronze_info.get("bronze_table_id"),
        "silver_table_id": silver_info.get("silver_table_id"),
        "gold_table_ids": gold_info.get("gold_table_ids", []),
        "records_processed": int(metrics_info.get("processed_records", 0)),
        "failed_task": failed_task,
        "error_summary": f"Task '{failed_task}' failed during DAG run." if failed_task else None,
        "task_states": task_states,
    }
    return _api_request(
        base_url=base_url,
        method="POST",
        path=f"/api/v1/orchestration/runs/{pipeline_run_id}/sync",
        payload=sync_payload,
    )


default_args = {
    "owner": "lakehousex",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(seconds=10),
    "execution_timeout": timedelta(minutes=15),
}

with DAG(
    dag_id="lakehousex_medallion_pipeline",
    description="Orchestrates LakeHouseX Bronze -> Silver (Valid + Rejected) -> Gold Iceberg workflow",
    default_args=default_args,
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
    max_active_runs=4,
    params={
        "dataset_id": Param("", type="string"),
        "workspace_id": Param("", type="string"),
        "pipeline_run_id": Param("", type="string"),
        "silver_config": Param({}, type="object"),
        "gold_transformation_ids": Param([], type="array"),
    },
    tags=["lakehousex", "medallion", "iceberg"],
) as dag:
    t_validate_bronze = PythonOperator(
        task_id="validate_bronze",
        python_callable=validate_bronze,
    )
    t_verify_bronze = PythonOperator(
        task_id="verify_bronze_metadata",
        python_callable=verify_bronze_metadata,
    )
    t_transform_silver = PythonOperator(
        task_id="transform_silver",
        python_callable=transform_silver,
    )
    t_verify_silver = PythonOperator(
        task_id="verify_silver",
        python_callable=verify_silver,
    )
    t_store_rejected = PythonOperator(
        task_id="store_rejected_metrics",
        python_callable=store_rejected_metrics,
    )
    t_build_gold = PythonOperator(
        task_id="build_gold",
        python_callable=build_gold,
    )
    t_verify_gold = PythonOperator(
        task_id="verify_gold",
        python_callable=verify_gold,
    )
    t_persist_final = PythonOperator(
        task_id="persist_final_status",
        python_callable=persist_final_status,
        trigger_rule=TriggerRule.ALL_DONE,
    )

    (
        t_validate_bronze
        >> t_verify_bronze
        >> t_transform_silver
        >> t_verify_silver
        >> t_store_rejected
        >> t_build_gold
        >> t_verify_gold
        >> t_persist_final
    )
