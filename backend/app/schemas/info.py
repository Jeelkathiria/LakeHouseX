"""Pydantic schema for platform info endpoint."""

from pydantic import BaseModel


class AppInfoResponse(BaseModel):
    """Application metadata response payload."""

    name: str
    api_version: str
    app_version: str
    environment: str
