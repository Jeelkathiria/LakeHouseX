"""Application metadata service."""

from app.core.config import Settings
from app.schemas.info import AppInfoResponse


class InfoService:
    """Service returning safe application and API version metadata."""

    def get_info(self, settings: Settings) -> AppInfoResponse:
        """Return safe platform identification metadata."""
        return AppInfoResponse(
            name=settings.app_name,
            api_version="v1",
            app_version=settings.app_version,
            environment=settings.environment,
        )


info_service = InfoService()
