"""Apache Airflow REST API client for triggering DAG runs and querying task status/logs."""

import logging
from typing import Any, Optional

import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import AirflowUnavailableError, ResourceNotFoundError

logger = logging.getLogger(__name__)


class AirflowAPIClient:
    """HTTP REST client communicating safely with Apache Airflow v1 API."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self._settings = settings or get_settings()

    @property
    def base_url(self) -> str:
        return self._settings.airflow_base_url.rstrip("/")

    def _auth(self) -> Optional[tuple[str, str]]:
        if self._settings.airflow_username and self._settings.airflow_password:
            return (self._settings.airflow_username, self._settings.airflow_password)
        return None

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Optional[dict[str, Any]] = None,
        expect_text: bool = False,
    ) -> Any:
        url = f"{self.base_url}{path}"
        headers = {"Accept": "text/plain" if expect_text else "application/json"}
        try:
            with httpx.Client(
                auth=self._auth(),
                timeout=float(self._settings.airflow_request_timeout_seconds),
            ) as client:
                resp = client.request(method=method.upper(), url=url, json=json_body, headers=headers)
        except (httpx.HTTPError, OSError) as exc:
            logger.error("Airflow connection error calling %s %s: %s", method, path, exc.__class__.__name__)
            raise AirflowUnavailableError(
                "Unable to connect to Apache Airflow API."
            ) from exc

        if resp.status_code == 404:
            raise ResourceNotFoundError(
                f"Airflow resource not found at '{path}'.",
                code="airflow_resource_not_found",
            )
        if resp.status_code >= 500:
            raise AirflowUnavailableError(
                f"Apache Airflow returned server error HTTP {resp.status_code}."
            )
        if resp.status_code >= 400:
            detail = resp.text[:300]
            raise AirflowUnavailableError(
                f"Apache Airflow rejected request ({resp.status_code}): {detail}",
                code="airflow_request_rejected",
            )
        return resp.text if expect_text else (resp.json() if resp.content else {})

    def get_health(self) -> dict[str, Any]:
        """Return Airflow `/health` response payload."""
        return self._request("GET", "/health")

    def unpause_dag(self, dag_id: str) -> dict[str, Any]:
        """Ensure target DAG is unpaused before triggering."""
        return self._request("PATCH", f"/api/v1/dags/{dag_id}", json_body={"is_paused": False})

    def trigger_dag_run(
        self,
        *,
        dag_id: str,
        dag_run_id: str,
        conf: dict[str, Any],
    ) -> dict[str, Any]:
        """Trigger a new Airflow DAG run with structured configuration."""
        return self._request(
            "POST",
            f"/api/v1/dags/{dag_id}/dagRuns",
            json_body={"dag_run_id": dag_run_id, "conf": conf},
        )

    def get_dag_run(self, *, dag_id: str, dag_run_id: str) -> dict[str, Any]:
        """Fetch live DAG run state from Airflow."""
        return self._request("GET", f"/api/v1/dags/{dag_id}/dagRuns/{dag_run_id}")

    def list_task_instances(self, *, dag_id: str, dag_run_id: str) -> list[dict[str, Any]]:
        """List all task instances and states for a DAG run."""
        data = self._request("GET", f"/api/v1/dags/{dag_id}/dagRuns/{dag_run_id}/taskInstances")
        return list(data.get("task_instances", []))

    def get_task_log(
        self,
        *,
        dag_id: str,
        dag_run_id: str,
        task_id: str,
        try_number: int = 1,
    ) -> str:
        """Retrieve task execution log text from Airflow."""
        return str(
            self._request(
                "GET",
                f"/api/v1/dags/{dag_id}/dagRuns/{dag_run_id}/taskInstances/{task_id}/logs/{try_number}",
                expect_text=True,
            )
        )
