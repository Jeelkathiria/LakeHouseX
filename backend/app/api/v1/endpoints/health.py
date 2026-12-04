"""Health check HTTP endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.health import DatabaseHealthResponse, HealthResponse
from app.services.health_service import health_service

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Application liveness check",
)
def read_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service liveness status and version."""
    return health_service.get_app_health(settings)


@router.get(
    "/database",
    response_model=DatabaseHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="PostgreSQL connectivity check",
)
def read_database_health(db: Session = Depends(get_db)) -> DatabaseHealthResponse:
    """Verify live PostgreSQL connectivity."""
    return health_service.get_database_health(db)
