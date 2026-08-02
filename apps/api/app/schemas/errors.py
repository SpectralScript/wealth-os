"""所有 HTTP API 共用的错误响应模型。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ApiErrorDetailRead(BaseModel):
    code: str
    title: str
    message: str
    category: str
    suggestion: str
    retryable: bool
    diagnostics: dict[str, object] = Field(default_factory=dict)
    request_id: str | None = None

    model_config = ConfigDict(extra="forbid")


class ApiErrorResponse(BaseModel):
    error: ApiErrorDetailRead
    detail: object


__all__ = ("ApiErrorDetailRead", "ApiErrorResponse")
