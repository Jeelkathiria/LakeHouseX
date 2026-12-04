"""Pydantic schemas for health check endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Application liveness response payload."""

    status: Literal["ok"]
    service: str
    version: str
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    """PostgreSQL connectivity health check response payload."""

    status: Literal["ok", "unavailable"]
    database: Literal["connected", "disconnected"]
    timestamp: datetime
    detail: str
