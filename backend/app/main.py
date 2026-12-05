"""FastAPI application factory and lifecycle configuration for LakeHouseX."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.bronze.spark_session import spark_session_manager
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.db.session import reset_db_state

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage application startup and clean resource shutdown."""
    settings = get_settings()
    logger.info(
        "Starting %s (%s) in %s environment",
        settings.app_name,
        settings.app_version,
        settings.environment,
    )
    yield
    spark_session_manager.stop()
    reset_db_state()
    logger.info("Shutdown complete for %s", settings.app_name)


def create_application() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(
        log_level=settings.log_level,
        json_logs=settings.is_production,
    )

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="LakeHouseX Backend API — End-to-End Data Lakehouse Platform",
        debug=settings.debug,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    if settings.cors_origins_list:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    register_exception_handlers(application)
    application.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return application


app = create_application()
