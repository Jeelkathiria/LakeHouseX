"""Shared pagination and common API schemas."""

from pydantic import BaseModel, Field


class PaginationMeta(BaseModel):
    """Pagination metadata returned on list endpoints."""

    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
