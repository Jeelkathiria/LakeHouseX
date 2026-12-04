"""Health check response schema."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response payload returned by the API health check endpoint."""

    status: str
    service: str
    version: str
    environment: str
