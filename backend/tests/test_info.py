"""Tests for info, OpenAPI documentation, and invalid route handling."""

from fastapi.testclient import TestClient


def test_info_endpoint(client: TestClient) -> None:
    """GET /api/v1/info returns application name, API version, and environment."""
    response = client.get("/api/v1/info")

    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "LakeHouseX"
    assert payload["api_version"] == "v1"
    assert "app_version" in payload
    assert "environment" in payload


def test_invalid_route_returns_consistent_404(client: TestClient) -> None:
    """Invalid routes return structured 404 JSON without stack traces."""
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["code"] == "not_found"
    assert "message" in payload["error"]


def test_openapi_and_swagger_docs_available(client: TestClient) -> None:
    """OpenAPI schema and Swagger UI endpoints are served properly."""
    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    paths = schema_resp.json()["paths"]
    assert "/api/v1/health" in paths
    assert "/api/v1/health/database" in paths
    assert "/api/v1/info" in paths

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
