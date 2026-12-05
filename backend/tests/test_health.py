"""Tests for application and database health endpoints."""

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import create_application


def test_app_health_endpoint(client: TestClient) -> None:
    """GET /api/v1/health returns 200 OK with application metadata."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "LakeHouseX"
    assert "version" in payload
    assert "timestamp" in payload


def test_database_health_endpoint_success(client: TestClient) -> None:
    """GET /api/v1/health/database succeeds against the isolated test DB."""
    response = client.get("/api/v1/health/database")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
    assert payload["detail"] == "PostgreSQL connection verified."


def test_database_health_endpoint_handles_db_failure_safely() -> None:
    """GET /api/v1/health/database returns 503 without leaking credentials on DB errors."""
    application = create_application()

    class FailingSession:
        def execute(self, *_args, **_kwargs):
            raise OperationalError(
                "SELECT 1",
                {},
                Exception("postgresql+psycopg://secret_user:super_secret@localhost:5432/db"),
            )

    def _override_failing_db():
        yield FailingSession()

    application.dependency_overrides[get_db] = _override_failing_db
    with TestClient(application) as failing_client:
        response = failing_client.get("/api/v1/health/database")

    assert response.status_code == 503
    payload = response.json()
    assert payload["error"]["code"] == "database_unavailable"
    assert "super_secret" not in response.text
    assert "secret_user" not in response.text
