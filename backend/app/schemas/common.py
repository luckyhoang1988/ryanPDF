"""Schema dùng chung: error contract + health."""

from typing import Any

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Cấu trúc lỗi thống nhất trả về cho FE."""

    code: str
    message: str
    detail: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str
    environment: str
    version: str
