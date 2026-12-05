"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1.endpoints.bronze import router as bronze_router
from app.api.v1.endpoints.datasets import router as datasets_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.info import router as info_router
from app.api.v1.endpoints.ingestion import router as ingestion_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(info_router)
api_v1_router.include_router(ingestion_router)
api_v1_router.include_router(datasets_router)
api_v1_router.include_router(bronze_router)
