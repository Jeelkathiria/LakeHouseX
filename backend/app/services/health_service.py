"""Health check business logic service."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import DatabaseUnavailableError
from app.db.session import check_database_connection
from app.schemas.health import DatabaseHealthResponse, HealthResponse


class HealthService:
    """Service encapsulating application and database health checks."""

    def get_app_health(self, settings: Settings) -> HealthResponse:
        """Build application liveness response."""
        return HealthResponse(
            status="ok",
            service=settings.app_name,
            version=settings.app_version,
            timestamp=datetime.now(timezone.utc),
        )

    def get_database_health(self, db: Session) -> DatabaseHealthResponse:
        """Verify live PostgreSQL connectivity via the injected database session."""
        is_connected, error_detail = check_database_connection(db)
        if not is_connected:
            raise DatabaseUnavailableError(
                error_detail or "Database service is currently unavailable."
            )

        return DatabaseHealthResponse(
            status="ok",
            database="connected",
            timestamp=datetime.now(timezone.utc),
            detail="PostgreSQL connection verified.",
        )


health_service = HealthService()
