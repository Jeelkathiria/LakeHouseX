"""Platform info HTTP endpoint."""

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.schemas.info import AppInfoResponse
from app.services.info_service import info_service

router = APIRouter(prefix="/info", tags=["System"])


@router.get(
    "",
    response_model=AppInfoResponse,
    status_code=status.HTTP_200_OK,
    summary="Application metadata",
)
def read_info(settings: Settings = Depends(get_settings)) -> AppInfoResponse:
    """Return application name, API version, and environment."""
    return info_service.get_info(settings)
