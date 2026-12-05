"""Centralized application exceptions and FastAPI error handlers."""

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base application exception with safe HTTP error serialization."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "application_error",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details


class DatabaseUnavailableError(AppError):
    """Raised when database connectivity or configuration is unavailable."""

    def __init__(self, message: str = "Database service is currently unavailable.") -> None:
        super().__init__(
            message=message,
            code="database_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class StorageUnavailableError(AppError):
    """Raised when object storage (MinIO) is unavailable or misconfigured."""

    def __init__(self, message: str = "Object storage service is currently unavailable.") -> None:
        super().__init__(
            message=message,
            code="storage_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class FileValidationError(AppError):
    """Raised when an uploaded file fails format, content, or schema validation."""

    def __init__(self, message: str, *, code: str = "invalid_file", details: Any = None) -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            details=details,
        )


class PayloadTooLargeError(AppError):
    """Raised when an uploaded file exceeds configured maximum size."""

    def __init__(self, message: str, *, details: Any = None) -> None:
        super().__init__(
            message=message,
            code="file_too_large",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            details=details,
        )


class DuplicateDatasetError(AppError):
    """Raised when an identical dataset payload already exists in the workspace."""

    def __init__(self, message: str, *, details: Any = None) -> None:
        super().__init__(
            message=message,
            code="duplicate_dataset",
            status_code=status.HTTP_409_CONFLICT,
            details=details,
        )


class ResourceNotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str, *, code: str = "not_found") -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status.HTTP_404_NOT_FOUND,
        )


class SparkProcessingError(AppError):
    """Raised when Spark session initialization or Iceberg processing fails."""

    def __init__(
        self,
        message: str = "Bronze Lakehouse processing failed.",
        *,
        code: str = "bronze_processing_error",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: Any = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status_code,
            details=details,
        )


class BronzeProcessingConflictError(AppError):
    """Raised when a concurrent or conflicting processing state prevents execution."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "bronze_processing_conflict",
        details: Any = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status.HTTP_409_CONFLICT,
            details=details,
        )


class AirflowUnavailableError(AppError):
    """Raised when Apache Airflow webserver/REST API is unavailable or fails."""

    def __init__(
        self,
        message: str = "Apache Airflow orchestration service is currently unavailable.",
        *,
        code: str = "airflow_unavailable",
        details: Any = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
        )


def _error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return body


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers that never leak secrets or tracebacks."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        sanitized_errors = [
            {
                "field": ".".join(str(part) for part in err.get("loc", [])),
                "message": err.get("msg", "Invalid input"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_payload(
                code="validation_error",
                message="Request validation failed.",
                details=sanitized_errors,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        code = "not_found" if exc.status_code == status.HTTP_404_NOT_FOUND else "http_error"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(code=code, message=str(exc.detail)),
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(
        _request: Request,
        exc: SQLAlchemyError,
    ) -> JSONResponse:
        logger.error("Database operation failed: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_error_payload(
                code="database_error",
                message="A database error occurred while processing the request.",
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                code="internal_server_error",
                message="An unexpected internal error occurred.",
            ),
        )
