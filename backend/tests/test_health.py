"""Tests for health endpoint and core settings."""

from fastapi.testclient import TestClient

from app.core.config import Settings


def test_health_check_returns_ok(client: TestClient) -> None:
    """GET /api/health returns 200 OK with expected service metadata."""
    response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "LakeHouseX"
    assert "version" in payload
    assert "environment" in payload


def test_cors_origins_parsing() -> None:
    """CORS_ORIGINS supports comma-separated and JSON array formats."""
    csv_settings = Settings(cors_origins="http://localhost:5173, https://example.com")
    assert csv_settings.cors_origins_list == [
        "http://localhost:5173",
        "https://example.com",
    ]

    json_settings = Settings(cors_origins='["http://localhost:5173", "http://localhost:3000"]')
    assert json_settings.cors_origins_list == [
        "http://localhost:5173",
        "http://localhost:3000",
    ]
