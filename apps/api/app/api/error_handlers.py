"""把所有 FastAPI 失败响应收敛为统一错误信封。"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.core.api_errors import build_api_error, sanitize_diagnostics

logger = logging.getLogger(__name__)
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._:-]{1,128}")


def register_api_error_handlers(app: FastAPI) -> None:
    app.middleware("http")(_request_id_middleware)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)


async def _request_id_middleware(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    request_id = _request_id(request)
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


async def _http_exception_handler(
    request: Request,
    error: Exception,
) -> JSONResponse:
    assert isinstance(error, StarletteHTTPException)
    request_id = _request_id(request)
    detail = error.detail
    structured = detail if isinstance(detail, Mapping) else {}
    code = (
        str(structured["code"])
        if isinstance(structured.get("code"), str)
        else _status_error_code(error.status_code)
    )
    message = (
        str(structured["message"])
        if isinstance(structured.get("message"), str)
        else (detail if isinstance(detail, str) else None)
    )
    raw_diagnostics = structured.get("diagnostics")
    diagnostics: Mapping[object, object] = (
        raw_diagnostics if isinstance(raw_diagnostics, Mapping) else {}
    )
    api_error = build_api_error(
        code,
        message=message,
        category=(
            str(structured["category"]) if isinstance(structured.get("category"), str) else None
        ),
        suggestion=(
            str(structured["suggestion"]) if isinstance(structured.get("suggestion"), str) else None
        ),
        retryable=(
            structured["retryable"]
            if isinstance(structured.get("retryable"), bool)
            else error.status_code >= 500
        ),
        diagnostics={str(key): value for key, value in diagnostics.items()},
        request_id=request_id,
    )
    canonical = api_error.as_dict()
    response_detail: object = canonical if structured else api_error.message
    return JSONResponse(
        status_code=error.status_code,
        content=jsonable_encoder({"error": canonical, "detail": response_detail}),
        headers={**(error.headers or {}), "X-Request-ID": request_id},
    )


async def _validation_exception_handler(
    request: Request,
    error: Exception,
) -> JSONResponse:
    assert isinstance(error, RequestValidationError)
    request_id = _request_id(request)
    encoded_issues = jsonable_encoder(error.errors())
    issues = _sanitize_validation_issues(encoded_issues)
    api_error = build_api_error(
        "validation_error",
        diagnostics={"issues": issues},
        request_id=request_id,
    )
    return JSONResponse(
        status_code=422,
        content=jsonable_encoder({"error": api_error.as_dict(), "detail": issues}),
        headers={"X-Request-ID": request_id},
    )


async def _unhandled_exception_handler(
    request: Request,
    error: Exception,
) -> JSONResponse:
    request_id = _request_id(request)
    route = request.scope.get("route")
    logger.exception(
        "未处理的 API 异常",
        extra={
            "request_id": request_id,
            "method": request.method,
            "route": getattr(route, "path", None),
            "exception_type": type(error).__name__,
        },
        exc_info=error,
    )
    api_error = build_api_error("internal_error", request_id=request_id)
    return JSONResponse(
        status_code=500,
        content={"error": api_error.as_dict(), "detail": api_error.message},
        headers={"X-Request-ID": request_id},
    )


def _request_id(request: Request) -> str:
    assigned = getattr(request.state, "request_id", None)
    if isinstance(assigned, str):
        return assigned
    provided = request.headers.get("X-Request-ID", "")
    return provided if _REQUEST_ID_PATTERN.fullmatch(provided) else str(uuid4())


def _status_error_code(status_code: int) -> str:
    if status_code in {401, 403}:
        return "permission_denied"
    if status_code == 404:
        return "resource_not_found"
    if status_code == 409:
        return "conflict"
    if status_code in {400, 405, 422}:
        return "invalid_request"
    if status_code in {502, 503, 504}:
        return "service_unavailable"
    if status_code >= 500:
        return "internal_error"
    return "request_failed"


def _sanitize_validation_issues(value: object) -> list[object]:
    if not isinstance(value, list):
        return []
    safe_issues: list[object] = []
    for raw_issue in value:
        if not isinstance(raw_issue, dict):
            safe_issues.append(raw_issue)
            continue
        issue = {str(key): item for key, item in raw_issue.items()}
        location = issue.get("loc")
        if isinstance(location, list) and any(
            _is_sensitive_field_name(str(part)) for part in location
        ):
            issue["input"] = "<已隐藏>"
        safe_issues.append(sanitize_diagnostics(issue))
    return safe_issues


def _is_sensitive_field_name(name: str) -> bool:
    return bool(
        re.search(
            r"(?i)(authorization|cookie|credential|password|secret|token|api[_-]?key)",
            name,
        )
    )


__all__ = ("register_api_error_handlers",)
